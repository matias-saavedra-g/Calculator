"""Natural-language + Wolfram-style math engine on top of SymPy.

Ported from the Flow Launcher "Solve" plugin (engine.py) and extended for the
Android Calculator app. See docs/ENGINE.md for the full description.

Public API (called from Kotlin through Chaquopy, see EngineService.kt):
    evaluate_json(text, ans="", quick=False, defs="[]", rates="{}") -> JSON string
        {"ok": bool, "rows": [{"t": title, "s": subtitle, "c": copy}], "ms": int,
         "store": {"set": {...}} | {"del": [names]} | {"clear": true}   (only after := / delvar)}
    warmup() -> "ready"

`quick=True` is used for the live preview while typing: it skips the expensive
"extras" (roots / derivative / integral of a bare expression).
`defs` is the JSON list of the user's stored definitions (`a := 2`, `f(x) := x^2`),
kept by the app; the engine itself is stateless between requests.
`rates` is the app's last download of CLP / UF / USD / EUR / UTM values (see load_rates).
`strict` (kept from the plugin) only answers input that clearly looks like math.
"""
import json
import re
import sys
import threading
import time

import sympy as sp
from mpmath.libmp import prec_to_dps
from sympy.parsing.sympy_parser import (
    parse_expr, standard_transformations, implicit_multiplication,
    implicit_application, function_exponentiation, convert_xor, rationalize,
    split_symbols_custom, _token_splittable,
)


class Nope(Exception):
    pass


# ------------------------------------------------------------------- round
def _round_real(x, n):
    """x rounded to n decimal places, ties away from zero (as on a TI calculator, not
    banker's rounding). Exact: works on the exact value, never on a binary float."""
    if x.is_Float:
        x = sp.Rational(str(x))
    neg = bool(x < 0)
    k = sp.floor(abs(x) * sp.Integer(10) ** n + sp.Rational(1, 2))
    if neg:
        k = -k
    if n <= 0:
        return k * sp.Integer(10) ** (-n)
    q = k / sp.Integer(10) ** n
    return sp.Float(q, max(15, len(str(abs(k))) + 1))


def _round_eval(cls, x, n=None):
    n = sp.Integer(0) if n is None else n
    if not (x.is_number and n.is_number):
        return None                                   # symbolic: stays round(x, n) until x has a value
    if not n.is_Integer:
        raise Nope("round(x, n): n must be a whole number of decimal places")
    if x.is_extended_real is False or (x.is_extended_real is None and sp.im(sp.N(x)) != 0):
        re_, im_ = sp.N(x, 50).as_real_imag()
        return _round_real(re_, n) + sp.I * _round_real(im_, n)
    if x in (sp.oo, -sp.oo, sp.zoo, sp.nan):
        return x
    return _round_real(x, n)


# round(x) / round(x, n): a SymPy function, so `round(x, 2) where x = 1/3` also works.
Round = type("round", (sp.Function,), {"nargs": (1, 2), "eval": classmethod(_round_eval)})

# ---------------------------------------------------------------- namespace
_FUNCS = """sin cos tan cot sec csc asin acos atan acot asec acsc atan2 sinh cosh
tanh coth sech csch asinh acosh atanh acoth exp log sqrt cbrt root Abs sign floor
ceiling factorial factorial2 binomial gamma loggamma beta zeta erf erfc erfinv Min
Max gcd lcm Mod re im arg conjugate fibonacci lucas bernoulli prime primepi
isprime totient divisors nextprime prevprime factorint LambertW besselj bessely
Heaviside DiracDelta Piecewise Matrix Rational Integer Float Symbol Function
Sum Product Integral Derivative Limit Eq""".split()
NS = {n: getattr(sp, n) for n in _FUNCS}
NS.update({
    "pi": sp.pi, "E": sp.E, "I": sp.I, "oo": sp.oo, "zoo": sp.zoo, "nan": sp.nan,
    "e": sp.E, "i": sp.I, "inf": sp.oo, "tau": 2 * sp.pi, "phi": sp.GoldenRatio,
    "deg": sp.pi / 180, "EulerGamma": sp.EulerGamma, "Catalan": sp.Catalan,
    "ln": sp.log, "lg": lambda x: sp.log(x, 10), "log10": lambda x: sp.log(x, 10),
    "log2": lambda x: sp.log(x, 2), "abs": sp.Abs, "ceil": sp.ceiling,
    "sgn": sp.sign, "max": sp.Max, "min": sp.Min, "mod": sp.Mod,
    "arcsin": sp.asin, "arccos": sp.acos, "arctan": sp.atan, "arccot": sp.acot,
    "arcsinh": sp.asinh, "arccosh": sp.acosh, "arctanh": sp.atanh,
    "choose": sp.binomial, "nCr": sp.binomial, "ncr": sp.binomial,
    "npr": lambda n, k: sp.factorial(n) / sp.factorial(n - k), "nPr": lambda n, k: sp.factorial(n) / sp.factorial(n - k),
    "fib": sp.fibonacci, "round": Round, "__builtins__": {},
})
MATH_WORDS = {k for k in NS if k.islower() and not k.startswith("_")}
NL_WORDS = set("""of for from to as with respect wrt the and at where when if is a an
solve derivative differentiate diff derive integrate integral antiderivative int
definite indefinite limit lim approaches sum summation product prod factor
factorize expand simplify roots zeros taylor maclaurin series expansion order
around about partial fractions apart det determinant inverse inv transpose
eigenvalues rank hex hexadecimal bin binary oct octal decimal digits decimals
places prime number factors factorization first second third fourth what
calculate compute evaluate find approx approximate numeric in or all numbers
integers between step ans""".split())
COMMANDS = re.compile(
    r"(solve|derivative|differentiate|diff|derive|d/d|d\^|integra|antiderivative|int\s|"
    r"limit|lim\s|sum\s|summation|product\s|prod\s|factor|expand|simplify|roots|zeros|"
    r"taylor|maclaurin|series|partial|apart|det|inverse|inv\s|transpose|eigenvalues|"
    r"rank\s|hex\s|bin\s|binary\s|oct\s|octal\s|prime|is\s|first|second|third|fourth|"
    r"\d+(st|nd|rd|th)\s|what|calculate|compute|evaluate|find|approx|numeric)", re.I)

_split = split_symbols_custom(lambda s: s not in NS and _token_splittable(s))
T = (convert_xor,) + standard_transformations + (
    _split, implicit_multiplication, implicit_application, function_exponentiation, rationalize)

# Greek letters are ordinary variable names (α, θ, Ω ...). π is not: clean() turns it into pi.
GREEK = "Α-Ωα-ωϑϕϵ"
_ALLOWED = re.compile(r"[0-9A-Za-z_\s+\-*/^%().,=<>!|\[\]" + GREEK + "]*")
PREF = "xyztuvwabcnmkrs"


# ------------------------------------------------- Wolfram Language subset
# `Head[arg, ...]` calls (capitalised head, '[' right after it) are rewritten
# before anything else. A command head that is the WHOLE input is turned into
# the natural-language form (so it gets the nice labels of the NL handlers);
# nested ones become SymPy constructors (Integral(...), Sum(...), ...), which
# `show()` evaluates with doit().
_WL_HEAD = re.compile(r"(?<![\w.])([A-Z][A-Za-z0-9]*)\[")
_WL_RENAME = {"ArcSin": "asin", "ArcCos": "acos", "ArcTan": "atan", "ArcCot": "acot",
              "ArcSinh": "asinh", "ArcCosh": "acosh", "ArcTanh": "atanh", "Log10": "log10",
              "Log2": "log2", "GCD": "gcd", "LCM": "lcm", "Abs": "Abs", "Mod": "Mod",
              "Max": "Max", "Min": "Min", "Sign": "sign", "Surd": "root", "Power": "Pow",
              "PrimePi": "primepi", "EulerPhi": "totient", "Divisors": "divisors",
              "Erf": "erf", "Erfc": "erfc", "Zeta": "zeta", "Gamma": "gamma",
              "Beta": "beta", "ProductLog": "LambertW", "Re": "re", "Im": "im",
              "Conjugate": "conjugate", "Arg": "arg", "Floor": "floor", "Ceiling": "ceiling"}


def _wl_split(s):
    """Split on top-level commas, respecting (), [] and {}."""
    parts, depth, cur = [], 0, ""
    for ch in s:
        if ch in "([{":
            depth += 1
        elif ch in ")]}":
            depth -= 1
        if ch == "," and depth == 0:
            parts.append(cur.strip())
            cur = ""
        else:
            cur += ch
    parts.append(cur.strip())
    return [p for p in parts if p != ""]


def _wl_list(a):
    """'{x, 0, 1}' -> ['x', '0', '1'];  'x' -> ['x']."""
    a = a.strip()
    if a.startswith("{") and a.endswith("}"):
        return _wl_split(a[1:-1])
    return [a]


def _wl_braces(s):
    return s.replace("{", "[").replace("}", "]")


def _wl_call(head, args, top):
    """Translate one Head[args] (args already translated recursively)."""
    a = args
    h = head
    paren = lambda x: "(%s)" % _wl_braces(x)
    if h in ("Solve", "NSolve", "Reduce", "Roots", "FindRoot"):
        eqs = ", ".join(_wl_list(a[0])) if a else ""
        if len(a) > 1:
            return "solve %s for %s" % (eqs, ", ".join(v for v in _wl_list(a[1]) if re.fullmatch(r"[A-Za-z]\w*", v)))
        return "solve %s" % eqs
    if h in ("Integrate", "NIntegrate") and a:
        spec = _wl_list(a[1]) if len(a) > 1 else []
        if top:
            if len(spec) == 3:
                return "integrate %s wrt %s from %s to %s" % (paren(a[0]), spec[0], paren(spec[1]), paren(spec[2]))
            return "integrate %s" % paren(a[0]) + (" wrt %s" % spec[0] if spec else "")
        if len(spec) == 3:
            return "Integral(%s, (%s, %s, %s))" % (_wl_braces(a[0]), spec[0], spec[1], spec[2])
        return "Integral(%s, %s)" % (_wl_braces(a[0]), spec[0] if spec else "x")
    if h == "D" and a:
        spec = _wl_list(a[1]) if len(a) > 1 else ["x"]
        n = spec[1] if len(spec) > 1 else "1"
        if top:
            return "%s derivative of %s wrt %s" % (n, paren(a[0]), spec[0])
        return "Derivative(%s, (%s, %s))" % (_wl_braces(a[0]), spec[0], n)
    if h in ("Sum", "NSum", "Product", "NProduct") and len(a) > 1:
        spec = _wl_list(a[1])
        kind = "product" if "Product" in h else "sum"
        if len(spec) == 2:
            spec = [spec[0], "1", spec[1]]
        if top:
            return "%s %s from %s = %s to %s" % (kind, paren(a[0]), spec[0], spec[1], spec[2])
        return "%s(%s, (%s, %s, %s))" % ("Product" if kind == "product" else "Sum",
                                         _wl_braces(a[0]), spec[0], spec[1], spec[2])
    if h == "Limit" and len(a) > 1:
        m = re.fullmatch(r"\s*([A-Za-z]\w*)\s*(?:->|→)\s*(.+)", a[1])
        if m:
            if top:
                return "limit of %s as %s -> %s" % (paren(a[0]), m.group(1), m.group(2))
            return "Limit(%s, %s, %s)" % (_wl_braces(a[0]), m.group(1), m.group(2))
    if h == "Series" and len(a) > 1 and top:
        spec = _wl_list(a[1])
        if len(spec) == 3:
            return "series %s around %s = %s order %s" % (paren(a[0]), spec[0], spec[1], spec[2])
    if top and len(a) == 1:
        simple = {"Factor": "factor", "Expand": "expand", "Simplify": "simplify",
                  "FullSimplify": "simplify", "Apart": "partial fractions", "Det": "det",
                  "Inverse": "inverse", "Transpose": "transpose", "Eigenvalues": "eigenvalues",
                  "MatrixRank": "rank", "FactorInteger": "prime factorization of",
                  "N": "numeric"}
        if h in simple:
            return "%s %s" % (simple[h], _wl_braces(a[0]))
        if h == "PrimeQ":
            return "is %s prime" % a[0]
    if h == "N" and len(a) == 2 and top:
        return "%s to %s digits" % (paren(a[0]), a[1])
    if h == "BaseForm" and len(a) == 2 and top:
        return "%s in %s" % (a[0], {"16": "hex", "2": "binary", "8": "octal"}.get(a[1].strip(), "decimal"))
    if h == "PrimeQ" and len(a) == 1:
        return "isprime(%s)" % a[0]
    # plain functions: Sin[x] -> sin(x), FactorInteger nested -> factorint(...)
    name = _WL_RENAME.get(h) or {"FactorInteger": "factorint", "Factor": "factor", "Expand": "expand",
                                 "Simplify": "simplify", "N": "N"}.get(h) or h.lower()
    return "%s(%s)" % (name, ", ".join(_wl_braces(x) for x in a))


def wolfram(s):
    """Rewrite Wolfram Language calls; returns s unchanged when there are none."""
    if not _WL_HEAD.search(s):
        return s
    whole = s.strip()

    def rewrite(text, top_level_ok):
        out, i = "", 0
        while True:
            m = _WL_HEAD.search(text, i)
            if not m:
                return out + text[i:]
            start, depth, j = m.end(), 1, m.end()
            while j < len(text) and depth:
                if text[j] == "[":
                    depth += 1
                elif text[j] == "]":
                    depth -= 1
                j += 1
            if depth:
                raise Nope("unbalanced [ ]")
            inner = text[start:j - 1]
            args = [rewrite(x, False) for x in _wl_split(inner)]
            is_top = top_level_ok and m.start() == 0 and j == len(text)
            out += text[i:m.start()] + _wl_call(m.group(1), args, is_top)
            i = j

    s = rewrite(whole, True)
    # WL constants and operators
    s = re.sub(r"\bInfinity\b", "oo", s)
    s = re.sub(r"\bDegree\b", "deg", s)
    s = re.sub(r"\bGoldenRatio\b", "phi", s)
    return s.replace("==", "=")


# ------------------------------------------------------------- LaTeX subset
# Only used when the input contains a backslash (or `^{` / `_{`), so plain and
# Wolfram input never reach it. LaTeX is rewritten into the engine's own syntax:
#   \frac{a}{b} -> ((a)/(b)),  \sqrt[n]{x} -> root(x, n),  x^{2y} -> x^(2y),  \alpha -> α
# A big operator that starts the input becomes the natural-language command, so it
# gets the same labels and fallbacks as typed input:
#   \int_0^1 x^2\,dx -> int (x^2) dx from (0) to (1)
#   \sum_{n=1}^{\infty} 1/n^2 -> sum (1/n^2) from n = (1) to (oo)
#   \lim_{x \to 0} f -> limit of (f) as x -> 0,   \frac{d}{dx} f -> d/dx f
# Elsewhere it becomes a SymPy constructor (Integral(...), Sum(...), ...).
_TEX_GREEK = dict(zip(
    "alpha beta gamma delta epsilon zeta eta theta iota kappa lambda mu nu xi omicron rho sigma tau "
    "upsilon phi chi psi omega Gamma Delta Theta Lambda Xi Pi Sigma Upsilon Phi Psi Omega".split(),
    "αβγδεζηθικλμνξορστυφχψωΓΔΘΛΞΠΣΥΦΨΩ"))
_TEX_GREEK.update(varepsilon="ε", vartheta="θ", varphi="φ", varrho="ρ", varsigma="σ", varpi="π")
_TEX_FUNCS = set("""sin cos tan cot sec csc arcsin arccos arctan sinh cosh tanh coth ln log exp
arg max min gcd lcm det""".split())
_TEX_WORDS = {
    "cdot": "*", "times": "*", "ast": "*", "div": "/", "le": "<=", "leq": "<=", "leqslant": "<=",
    "ge": ">=", "geq": ">=", "geqslant": ">=", "neq": "!=", "ne": "!=", "lt": "<", "gt": ">",
    "to": "->", "rightarrow": "->", "longrightarrow": "->", "infty": "oo", "pi": "pi",
    "circ": "deg", "degree": "deg", "mid": "|", "vert": "|", "lvert": "|", "rvert": "|", "|": "|",
    "lfloor": "floor(", "rfloor": ")", "lceil": "ceiling(", "rceil": ")",
    "%": "%", "{": "(", "}": ")", "lbrace": "(", "rbrace": ")",
}
_TEX_SKIP = set(""", ; : ! quad qquad displaystyle textstyle left right big Big bigg Bigg bigl bigr
Bigl Bigr biggl biggr Biggl Biggr middle limits nolimits \\""".split()) | {" "}
_TEX_STYLE = {"mathrm", "mathit", "mathbf", "mathsf", "mathnormal", "boldsymbol", "bm"}
_TEX_TEXT = {"text", "textrm", "textit", "mbox", "operatorname"}
_TEX_MATRIX = {"matrix", "pmatrix", "bmatrix", "Bmatrix", "vmatrix", "smallmatrix", "array"}
_TEX_D = r"(?:d|\\mathrm\s*\{\s*d\s*\}|\\operatorname\s*\{\s*d\s*\}|\\partial)"
_TEX_DIFF = re.compile(r"(?<![A-Za-z_" + GREEK + r"])d\s*([A-Za-z" + GREEK + r"])(?![\w(])")


def _tex_cmd(s, i):
    """s[i] == '\\' -> (command name, index after it)."""
    j = i + 1
    if j < len(s) and s[j].isalpha():
        while j < len(s) and s[j].isalpha():
            j += 1
        return s[i + 1:j], j
    return s[i + 1:j + 1], j + 1          # \, \{ \\ ...


def _tex_skip(s, i):
    while i < len(s) and s[i] == " ":
        i += 1
    return i


def _tex_arg(s, i):
    """Next macro argument: {group}, \\command or one character -> (raw text, index after)."""
    i = _tex_skip(s, i)
    if i >= len(s):
        raise Nope("missing LaTeX argument")
    if s[i] == "{":
        depth, j = 1, i + 1
        while j < len(s) and depth:
            if s[j] == "\\":
                j += 2
                continue
            depth += {"{": 1, "}": -1}.get(s[j], 0)
            j += 1
        if depth:
            raise Nope("unbalanced { }")
        return s[i + 1:j - 1], j
    if s[i] == "\\":
        _, j = _tex_cmd(s, i)
        return s[i:j], j
    return s[i], i + 1


def _tex_paren(s, i):
    """Argument of a function such as \\log_b: (…), \\left(…\\right), {…} or one token."""
    i = _tex_skip(s, i)
    if s.startswith("\\left", i):
        i = _tex_skip(s, i + 5)
    if i < len(s) and s[i] == "(":
        depth, j = 1, i + 1
        while j < len(s) and depth:
            depth += {"(": 1, ")": -1}.get(s[j], 0)
            j += 1
        if depth:
            raise Nope("unbalanced ( )")
        return _tex(s[i + 1:j - 1], False), j
    m = re.compile(r"[\w.]+").match(s, i)
    if m and s[i] != "{":
        return m.group(), m.end()
    raw, j = _tex_arg(s, i)
    return _tex(raw, False), j


def _tex_limits(s, j):
    """Optional _{lo} and ^{hi} after \\int, \\sum, \\lim (any order) -> (lo, hi, index)."""
    lo = hi = None
    while True:
        k = _tex_skip(s, j)
        if s.startswith("\\limits", k) or s.startswith("\\nolimits", k):
            j = _tex_cmd(s, k)[1]
            continue
        if k < len(s) and s[k] in "_^":
            raw, j = _tex_arg(s, k + 1)
            v = _tex(raw, False).strip()
            if s[k] == "_":
                lo = v
            else:
                hi = v
            continue
        return lo, hi, j


def _tex_dfrac(a, b):
    """\\frac{d}{dx}, \\frac{d^2}{dx^2}, \\frac{\\partial}{\\partial x} -> (variable, order)."""
    m1 = re.fullmatch(r"\s*%s\s*(?:\^\s*\{?\s*(\d+)\s*\}?)?\s*" % _TEX_D, a)
    m2 = re.fullmatch(r"\s*%s\s*([A-Za-z]|\\[A-Za-z]+)\s*(?:\^\s*\{?\s*(\d+)\s*\}?)?\s*" % _TEX_D, b)
    if not (m1 and m2):
        return None
    var = m2.group(1)
    if var.startswith("\\"):
        var = _TEX_GREEK.get(var[1:])
        if not var:
            return None
    return var, int(m1.group(1) or m2.group(2) or 1)


def _tex_split_d(body):
    """'x^2 dx + 1' -> ('x^2', 'x', ' + 1'): the integrand ends at the top-level differential."""
    depth = 0
    for k, ch in enumerate(body):
        if ch in "([":
            depth += 1
        elif ch in ")]":
            depth -= 1
        elif ch == "d" and depth == 0:
            m = _TEX_DIFF.match(body, k)
            if m:
                return body[:k].strip() or "1", m.group(1), body[m.end():]
    return body.strip() or "1", None, ""


def _tex(s, top):
    """Translate a LaTeX fragment. `top`: s is the whole input (big operators may become commands)."""
    out, i, n = "", 0, len(s)
    while i < n:
        c = s[i]
        if c == "{":
            raw, i = _tex_arg(s, i)
            out += "(" + _tex(raw, False) + ")"
            continue
        if c == "}":
            raise Nope("unbalanced { }")
        if c == "&":
            raise Nope("& is only allowed inside a matrix")
        if c in "^_":
            raw, i = _tex_arg(s, i + 1)
            inner = _tex(raw, False).strip()
            if c == "_":
                if not re.fullmatch(r"\w+", inner):
                    raise Nope("unsupported subscript _{%s}" % raw)
                out += "_" + inner                       # x_{12} -> x_12 (one variable)
            elif inner == "deg":
                out += " deg "                           # 90^\circ
            elif re.fullmatch(r"\d+|[^\W\d]|[+-]", inner):
                out += "^" + inner
            else:
                out += "^(" + inner + ")"
            continue
        if c != "\\":
            out += c
            i += 1
            continue

        name, j = _tex_cmd(s, i)
        lead = top and not out.strip()
        rest = lambda k: _tex(s[k:], False).strip()

        if name in _TEX_SKIP:
            if name in ("left", "right") and j < n and s[j] == ".":
                j += 1                                   # \left. … \right|
            out += " " if name in (",", ";", ":", " ", "quad", "qquad", "\\") else ""
            i = j
        elif name in _TEX_GREEK:
            out += _TEX_GREEK[name]
            i = j
        elif name in _TEX_WORDS:
            out += " %s " % _TEX_WORDS[name]
            i = j
        elif name in ("frac", "dfrac", "tfrac", "cfrac"):
            a, j = _tex_arg(s, j)
            b, j = _tex_arg(s, j)
            d = _tex_dfrac(a, b)
            if not d:
                out += "((%s)/(%s))" % (_tex(a, False), _tex(b, False))
                i = j
                continue
            var, order = d
            body = rest(j)
            if not body:
                raise Nope("d/d%s needs an expression after it" % var)
            if lead:
                sup = "^%d" % order if order > 1 else ""
                return "d%s/d%s%s %s" % (sup, var, sup, body)
            return out + "Derivative(%s, (%s, %d))" % (body, var, order)
        elif name == "sqrt":
            k = _tex_skip(s, j)
            index = None
            if k < n and s[k] == "[":
                e = s.find("]", k)
                if e < 0:
                    raise Nope("unbalanced [ ]")
                index, j = _tex(s[k + 1:e], False), e + 1
            a, i = _tex_arg(s, j)
            out += "root(%s, %s)" % (_tex(a, False), index) if index else "sqrt(%s)" % _tex(a, False)
        elif name in ("binom", "dbinom", "tbinom"):
            a, j = _tex_arg(s, j)
            b, i = _tex_arg(s, j)
            out += "binomial(%s, %s)" % (_tex(a, False), _tex(b, False))
        elif name == "log" and s[_tex_skip(s, j):_tex_skip(s, j) + 1] == "_":
            raw, j = _tex_arg(s, _tex_skip(s, j) + 1)
            base = _tex(raw, False).strip()
            named = {"10": "log10", "2": "log2", "e": "ln"}.get(base)
            if named:
                out += " %s " % named
                i = j
            else:
                arg, i = _tex_paren(s, j)
                out += " log(%s, %s) " % (arg, base)
        elif name in _TEX_FUNCS:
            out += " %s " % name
            i = j
        elif name in _TEX_STYLE:
            raw, i = _tex_arg(s, j)
            out += _tex(raw, False)                      # \mathrm{d}x -> dx
        elif name in _TEX_TEXT:
            raw, i = _tex_arg(s, j)
            out += " %s " % raw
        elif name in ("int", "intop"):
            lo, hi, j = _tex_limits(s, j)
            if (lo is None) != (hi is None):
                raise Nope("a definite integral needs both limits")
            body, var, after = _tex_split_d(_tex(s[j:], False))
            if lead and not after.strip():
                return "int (%s)%s%s" % (body, " d" + var if var else "",
                                         " from (%s) to (%s)" % (lo, hi) if lo is not None else "")
            v = var or "x"
            spec = "(%s, %s, %s)" % (v, lo, hi) if lo is not None else v
            return out + "Integral(%s, %s)" % (body, spec) + after
        elif name in ("sum", "prod"):
            lo, hi, j = _tex_limits(s, j)
            if lo is None or hi is None:
                raise Nope("\\%s needs limits, e.g. \\%s_{n=1}^{10}" % (name, name))
            var, a = [p.strip() for p in lo.split("=", 1)] if "=" in lo else (None, lo)
            body = rest(j)
            if not body:
                raise Nope("\\%s needs an expression after its limits" % name)
            if lead:
                frm = "%s = (%s)" % (var, a) if var else "(%s)" % a
                return "%s (%s) from %s to (%s)" % (name, body, frm, hi)
            return out + "%s(%s, (%s, %s, %s))" % ("Sum" if name == "sum" else "Product", body, var or "n", a, hi)
        elif name == "lim":
            lo, _, j = _tex_limits(s, j)
            m = re.fullmatch(r"\s*(\S+?)\s*->\s*(.+)", lo or "")
            if not m:
                raise Nope("\\lim needs a limit point, e.g. \\lim_{x \\to 0}")
            var, target = m.group(1), re.sub(r"\^\(?([+-])\)?$", r"\1", m.group(2).strip())
            body = rest(j)
            if not body:
                raise Nope("\\lim needs an expression after it")
            if lead:
                return "limit of (%s) as %s -> %s" % (body, var, target)
            return out + "Limit(%s, %s, %s)" % (body, var, target.rstrip("+-"))
        elif name == "begin":
            env, j = _tex_arg(s, j)
            env = env.strip()
            if env not in _TEX_MATRIX:
                raise Nope("unsupported LaTeX environment %s" % env)
            end = s.find("\\end{%s}" % env, j)
            if end < 0:
                raise Nope("missing \\end{%s}" % env)
            body, i = s[j:end], end + len("\\end{%s}" % env)
            if env == "array":
                body = re.sub(r"^\s*\{[^{}]*\}", "", body)   # column spec {cc}
            rows = [r for r in re.split(r"\\\\", body.replace("\\hline", "")) if r.strip()]
            cells = "[%s]" % ", ".join("[%s]" % ", ".join(_tex(c, False).strip() for c in r.split("&")) for r in rows)
            if env == "vmatrix":
                if not lead:
                    raise Nope("a vmatrix determinant must start the input")
                out += "det "
            out += cells
        else:
            raise Nope("unsupported LaTeX command \\%s" % name)
    return out


def latex(s):
    """Rewrite LaTeX math into the engine's syntax; returns s unchanged when it isn't LaTeX."""
    t = s.strip()
    for a, b in (("$$", "$$"), ("$", "$"), ("\\(", "\\)"), ("\\[", "\\]")):
        if len(t) > len(a) + len(b) and t.startswith(a) and t.endswith(b):
            t = t[len(a):-len(b)].strip()
            break
    if "\\" not in t and not re.search(r"[\^_]\s*\{", t):
        return t if t != s.strip() else s
    out = _tex(t, True)
    out = re.sub(r"\s+", " ", out)
    out = re.sub(r"\s+(?=[\^_)\],])", "", out)
    out = re.sub(r"(?<=[(\[])\s+", "", out)
    return out.strip()


# --------------------------------------------------------- user definitions
# `a := 2`, `f(x) := x^2 + 1` (TI-Nspire `:=` / Define, MATLAB-style workspace). The app
# keeps them in variables.json and sends them with every request as
#   [{"name": "a", "params": [], "value": "2"}, {"name": "f", "params": ["x"], "value": "x**2 + 1"}]
# `value` is SymPy's sstr() of the value computed when it was defined (as on the TI: the
# right-hand side is evaluated once, with the definitions that existed then).
VARS = {}       # name -> SymPy value   (variables)
FUNCS = {}      # name -> sp.Lambda      (functions)
_DEFS_SRC = None
_STORE_NS = {k: getattr(sp, k) for k in dir(sp) if not k.startswith("_")}
_STORE_NS.update(NS)
_STORE_NS.update({"round": Round, "__builtins__": {}})
_NAME = r"[A-Za-z" + GREEK + r"][A-Za-z0-9_" + GREEK + r"]*"
_DEFINE = re.compile(
    r"\s*(?:define\s+)?(" + _NAME + r")\s*(?:[(\[]\s*(" + _NAME + r"_?(?:\s*,\s*" + _NAME + r"_?)*)\s*[)\]])?"
    r"\s*:=\s*(.+)", re.I | re.S)
_DEFINE_TI = re.compile(
    r"\s*define\s+(" + _NAME + r")\s*(?:[(\[]\s*(" + _NAME + r"_?(?:\s*,\s*" + _NAME + r"_?)*)\s*[)\]])?"
    r"\s*=\s*(.+)", re.I | re.S)
_DELVAR = re.compile(r"\s*(delvar|clearvars|clear|unassign)\b\s*(.*?)\s*", re.I | re.S)
_RESERVED = {"ans", "define", "delvar", "clear", "clearvars", "unassign", "round"}


def reserved(name):
    low = name.lower()
    if name in NS or low in _RESERVED:
        return True
    # one letter is always a valid name (except e, i, E, I); words such as `to`, `in`, `sin` are not
    return len(name) > 1 and (low in NL_WORDS or low in MATH_WORDS or low in {w.lower() for w in NS})


def _parse_stored(s, params=()):
    if "__" in s:
        raise ValueError("bad stored value")
    loc = {n: sp.Symbol(n) for n in VARS}
    loc.update(FUNCS)
    loc.update({p: sp.Symbol(p) for p in params})
    return parse_expr(s, local_dict=loc, global_dict=dict(_STORE_NS), transformations=standard_transformations)


def load_defs(js):
    """Rebuild VARS / FUNCS from the app's JSON (cached: unchanged JSON is not parsed again)."""
    global _DEFS_SRC
    js = js or "[]"
    if js == _DEFS_SRC:
        return
    VARS.clear()
    FUNCS.clear()
    for d in json.loads(js):
        try:
            name, params = str(d["name"]), [str(p) for p in d.get("params") or []]
            val = _parse_stored(str(d["value"]), params)
            if params:
                FUNCS[name] = sp.Lambda(tuple(sp.Symbol(p) for p in params), val)
            else:
                VARS[name] = val
        except Exception:
            pass                                    # one broken entry must not break the calculator
    _DEFS_SRC = js


def bind(e, keep=()):
    """Replace stored variables left inside e (a value defined in terms of a name that was
    defined later), except the names in `keep` (the variable of an integral, a solve …)."""
    d = {sp.Symbol(n): v for n, v in VARS.items() if n not in keep}
    if not d or not hasattr(e, "subs"):
        return e
    for _ in range(8):
        new = e.subs(d)
        if new == e:
            break
        e = new
    return e


# ------------------------------------------------------------------ parsing
def clean(q):
    s = q.strip().rstrip("?").strip()
    s = re.sub(r"√\s*(\d+(?:\.\d+)?|[A-Za-z]\w*)", r"sqrt(\1)", s)
    for a, b in (("×", "*"), ("·", "*"), ("÷", "/"), ("−", "-"), ("–", "-"), ("π", "pi"),
                 ("√", "sqrt"), ("∞", "oo"), ("²", "^2"), ("³", "^3"), ("≤", "<="),
                 ("≥", ">="), ("≠", "!="), ("°", " deg"), ("→", "->"), ("**", "^"), ("==", "="),
                 ("∫", "int "), ("∑", "sum "), ("∏", "prod "), ("{", "["), ("}", "]"),
                 (" ", " "), ("’", "'"), ("“", '"'), ("”", '"')):
        s = s.replace(a, b)
    s = re.sub(r"^(what\s+is|what's|whats|calculate|compute|evaluate|find)\s+(the\s+)?", "", s, flags=re.I)
    for pat, rep in ((r"\bdivided\s+by\b", "/"), (r"\b(times|multiplied\s+by)\b", "*"),
                     (r"\bplus\b", "+"), (r"\bminus\b", "-"), (r"\bsquared\b", "^2"),
                     (r"\bcubed\b", "^3"), (r"\bto\s+the\s+power\s+of\b", "^"),
                     (r"\bsquare\s+root\s+of\b", "sqrt"), (r"\bcube\s+root\s+of\b", "cbrt"),
                     (r"\binfinity\b", "oo"), (r"\bmod\b", "%"),
                     (r"(\d+(?:\.\d+)?)\s*%\s*of\b", r"(\1/100)*"),
                     (r"(\d+(?:\.\d+)?)\s*%(?!\s*[\w(])", r"(\1/100)")):
        s = re.sub(pat, rep, s, flags=re.I)
    s = re.sub(r"\b0x[0-9a-f]+\b|\b0b[01]+\b|\b0o[0-7]+\b", lambda m: str(int(m.group(), 0)), s, flags=re.I)
    s = re.sub(r"\|([^|]+)\|", r"Abs(\1)", s)

    def fix_case(m):
        w = m.group()
        return w.lower() if len(w) > 1 and w not in NS and w.lower() in (MATH_WORDS | NL_WORDS) else w
    s = re.sub(r"[A-Za-z_]+", fix_case, s).strip()
    # Phone-friendly function application (as Wolfram Alpha does):
    #   sinx -> sin(x),  lnx -> ln(x),  cos2x -> cos(2x),  sinhx -> sinh(x);  sinh / sin(x) untouched
    #   sinθ -> sin(θ)
    s = re.sub(r"\b([a-z]+)(\d*(?:\.\d+)?)([a-zΑ-Ωα-ωϑϕϵ])?\b", _fn_apply, s)
    return s


_FN1 = sorted("""sin cos tan cot sec csc asin acos atan acot asec acsc sinh cosh tanh coth sech
csch asinh acosh atanh arcsin arccos arctan ln log exp sqrt cbrt abs""".split(), key=len, reverse=True)


def _fn_apply(m):
    w = m.group(0)
    if w in NS or w in NL_WORDS or w in VARS or w in FUNCS:     # a variable named `cost` is not cos(t)
        return w
    letters, digits, var = m.group(1), m.group(2), m.group(3)
    if digits and var:                       # cos2x
        return "%s(%s%s)" % (letters, digits, var) if letters in _FN1 else w
    if var and not var.isascii():            # sinθ (an ASCII letter is never split off here)
        return "%s(%s)" % (letters, var) if letters in _FN1 else w
    if digits or var:
        return w
    for fn in _FN1:                          # sinx, lnx, sinhx
        if letters.startswith(fn) and len(letters) == len(fn) + 1:
            return "%s(%s)" % (fn, letters[-1])
    return w


def P(s, loc=None, subst=True):
    """Parse s. Stored variables are replaced by their values unless they are in `loc`
    (bound variables) or subst is False (then they stay symbols: used to pick the variable)."""
    s = s.strip().strip(",;")
    if not s:
        raise Nope("empty")
    if not _ALLOWED.fullmatch(s) or "__" in s or re.search(r"\.\s*[A-Za-z_]|[A-Za-z_)\]]\s*\.", s):
        raise Nope("unsupported characters")
    # sympy's implicit application chokes on "ln e^3" / "sin pi^2" (constant ^ power)
    s = re.sub(r"(?<=[A-Za-z] )(pi|e|i|E|I|oo|tau|phi)\^(-?[\w.]+|\([^()]*\))(?!\s*\^)", r"(\1^\2)", s)
    local = {n: (v if subst else sp.Symbol(n)) for n, v in VARS.items()}
    local.update(FUNCS)
    local.update(loc or {})
    r = parse_expr(s, local_dict=local, global_dict=dict(NS), transformations=T)
    if isinstance(r, (list, tuple)):
        r = sp.Matrix(r)
    if isinstance(r, (bool, int, float)):
        r = sp.sympify(r)
    if not isinstance(r, (sp.Basic, sp.MatrixBase)) or isinstance(r, sp.FunctionClass):
        raise Nope("not an expression")
    return bind(r, keep=(loc or {}).keys()) if subst else r


def split_top(s):
    parts, depth, cur = [], 0, ""
    for ch in s:
        if ch in "([":
            depth += 1
        elif ch in ")]":
            depth -= 1
        if ch in ",;" and depth == 0:
            parts.append(cur)
            cur = ""
        else:
            cur += ch
    parts.append(cur)
    return [p.strip() for p in parts if p.strip()]


def symkey(sym):
    n = sym.name
    return (n in VARS, PREF.index(n) if n in PREF else len(PREF), n)    # undefined names first


def pick(expr, hint=None, loc=None):
    if hint:
        return sp.Symbol(hint)
    syms = sorted(expr.free_symbols, key=symkey)
    return syms[0] if syms else sp.Symbol("x")


def parse_with_var(body, var=None):
    """(expression, variable) for commands with an optional variable (d/dx, int, series).
    The variable is chosen before stored values are substituted, so `int x^2` still
    integrates in x when x := 2 is stored, while other stored names (a := 3) get their values."""
    v = sp.Symbol(var) if var else pick(P(body, subst=False))
    return P(body, {v.name: v}), v


# --------------------------------------------------------------- formatting
def pretty(s):
    s = s.replace("**", "^")
    s = re.sub(r"\boo\b", "∞", s)
    s = re.sub(r"\bzoo\b", "complex ∞", s)
    s = re.sub(r"\bpi\b", "π", s)
    s = re.sub(r"\bI\b", "i", s)
    s = re.sub(r"\bE\b", "e", s)
    s = re.sub(r"(?<![\^\w.])(\d+)\*(?=[A-Za-zπ(" + GREEK + "])", r"\1", s)
    return s


def fmt(e):
    if isinstance(e, sp.MatrixBase):
        return "[" + ", ".join("[" + ", ".join(fmt(c) for c in row) + "]" for row in e.tolist()) + "]"
    if isinstance(e, (list, tuple)):
        return ", ".join(fmt(x) for x in e)
    if isinstance(e, dict):
        return ", ".join("%s: %s" % (fmt(k), fmt(v)) for k, v in e.items())
    if isinstance(e, sp.Float):
        return dec(e, max(15, prec_to_dps(e._prec)))     # round(x, 20) keeps all 20 decimals
    if isinstance(e, sp.Basic) and e.is_number and e.has(sp.Float):
        return dec(e, 15)
    return pretty(sp.sstr(e))


def dec(e, digits=10):
    s = sp.sstr(sp.N(e, digits))
    s = re.sub(r"(\.\d*?[1-9])0+(?!\d)", r"\1", s)
    s = re.sub(r"\.0+(?!\d)", "", s)
    return re.sub(r"(\d)\*i\b", r"\1i", pretty(s))      # 0.5*I -> 0.5i


def is_exact_simple(e):
    return isinstance(e, sp.Basic) and (e.is_Integer or e.is_Float)


def needs_approx(e):
    """Whether a number reads differently as a decimal: 649/100, √2, π/4, but not 7 or 2.5
    already written as a float. Fractions count, so every exact answer gets its decimal."""
    return isinstance(e, sp.Basic) and e.is_number and fmt(e) != dec(e)


def row(title, sub, copy=None):
    return {"t": title, "s": sub, "c": copy if copy is not None else title}


def fmt_set(S, v):
    if isinstance(S, sp.FiniteSet):
        return ",  ".join("%s = %s" % (v, fmt(x)) for x in S)
    if isinstance(S, sp.ImageSet):
        lam = S.lamda
        return "%s = %s" % (v, fmt(lam.expr.subs(lam.variables[0], sp.Symbol("n"))))
    if isinstance(S, sp.Union):
        return ",  ".join(fmt_set(a, v) for a in S.args)
    if S is sp.S.Reals:
        return "all real %s" % v
    if S is sp.S.Complexes:
        return "all %s" % v
    return "%s ∈ %s" % (v, pretty(sp.sstr(S)))


def interval_text(S):
    if isinstance(S, sp.Interval):
        return "%s%s, %s%s" % ("(" if S.left_open else "[", fmt(S.start), fmt(S.end), ")" if S.right_open else "]")
    if isinstance(S, sp.Union):
        return " ∪ ".join(interval_text(a) for a in S.args)
    if isinstance(S, sp.FiniteSet):
        return "{%s}" % ", ".join(fmt(x) for x in S)
    if S is sp.S.EmptySet:
        return "∅"
    return pretty(sp.sstr(S))


def ineq_text(S, v):
    if S is sp.S.EmptySet:
        return "No solution"
    if S == sp.S.Reals:
        return "True for every real %s" % v
    if isinstance(S, sp.Interval):
        lo = "<" if S.left_open else "≤"
        hi = "<" if S.right_open else "≤"
        if S.start == -sp.oo:
            return "%s %s %s" % (v, hi, fmt(S.end))
        if S.end == sp.oo:
            return "%s %s %s" % (v, ">" if S.left_open else "≥", fmt(S.start))
        return "%s %s %s %s %s" % (fmt(S.start), lo, v, hi, fmt(S.end))
    if isinstance(S, sp.Union):
        return "  or  ".join(ineq_text(a, v) for a in S.args)
    if isinstance(S, sp.FiniteSet):
        return ",  ".join("%s = %s" % (v, fmt(x)) for x in S)
    raise ValueError("unsupported set")


def fmt_bool(b):
    s = pretty(sp.sstr(b))
    s = re.sub(r"\(-∞ < \w+\) & |\s*& \(\w+ < ∞\)", "", s)
    s = s.replace("&", "and").replace("|", "or")
    if " and " not in s and " or " not in s:
        s = s.strip("()")
    return s


# ------------------------------------------------------------------ solving
REL = re.compile(r"(<=|>=|!=|=|<|>)")
RELF = {"=": sp.Eq, "<": sp.Lt, ">": sp.Gt, "<=": sp.Le, ">=": sp.Ge, "!=": sp.Ne}


def parse_rels(part, loc):
    toks = REL.split(part)
    if len(toks) == 1:
        return None
    exprs = [P(t, loc) for t in toks[0::2]]
    return [(exprs[k], op, exprs[k + 1]) for k, op in enumerate(toks[1::2])]


def do_solve(text, vars_text=None):
    loc, want = {}, None
    parts = split_top(re.sub(r"\s+and\s+", ",", text))
    if vars_text:
        names = [n for n in re.findall(r"[A-Za-z" + GREEK + r"]\w*", vars_text) if n != "and"]
        loc = {n: sp.Symbol(n) for n in names}
        want = [loc[n] for n in names]
    elif VARS:
        # Stored values are used (a := 3: `solve a x = 6` -> x = 2). When every unknown is a
        # stored name (`solve x^2 = 4` with x := 2), solve for those instead of answering True.
        names = set()
        for part in parts:
            for side in REL.split(part)[0::2]:
                names |= {s.name for s in P(side, subst=False).free_symbols}
        if names and all(n in VARS for n in names):
            loc = {n: sp.Symbol(n) for n in names}
    rels = []
    for part in parts:
        r = parse_rels(part, loc)
        rels += r if r else [(P(part, loc), "=", sp.Integer(0))]
    syms = sorted(set().union(*[(a - b).free_symbols for a, _, b in rels]), key=symkey)
    shown = ",  ".join("%s %s %s" % (fmt(a), o, fmt(b)) for a, o, b in rels)
    if not syms:
        ok = all(bool(sp.simplify(RELF[o](a, b))) for a, o, b in rels)
        return [row("True" if ok else "False", "Is %s ?" % shown)]
    if want is None:
        want = syms[:1] if len(rels) == 1 else syms[:min(len(rels), len(syms))]
    interp = "Solve  %s  for %s" % (shown, ", ".join(map(str, want)))

    if any(o != "=" for _, o, _ in rels):
        v = want[0]
        res = sp.reduce_inequalities([RELF[o](a, b) for a, o, b in rels], v)
        try:
            S = res.as_set()
            return [row(ineq_text(S, v), interp), row("%s ∈ %s" % (v, interval_text(S)), "Interval notation")]
        except Exception:
            return [row(fmt_bool(res), interp)]

    eqs = [a - b for a, _, b in rels]
    if len(eqs) == 1 and len(want) == 1:
        return solve_one(eqs[0], want[0], interp)
    sols = sp.solve(eqs, want, dict=True)
    if not sols:
        return [row("No solution found", interp)]
    rows = []
    for k, d in enumerate(sols[:6]):
        title = ",  ".join("%s = %s" % (v, fmt(sp.simplify(d[v]))) for v in want if v in d)
        rows.append(row(title, interp if k == 0 else "Solution %d of %d" % (k + 1, len(sols))))
        if any(needs_approx(d[v]) for v in d):
            rows.append(row(",  ".join("%s ≈ %s" % (v, dec(d[v])) for v in want if v in d), "Decimal approximation"))
    return rows


def solve_one(eq, v, interp):
    rows = []
    try:
        sols = sp.solve(eq, v)
    except NotImplementedError:
        sols = []
    if isinstance(sols, dict):
        sols = list(sols.values())
    sols = list(dict.fromkeys(sols))
    periodic = eq.has(sp.sin, sp.cos, sp.tan, sp.cot, sp.sec, sp.csc)
    if not sols:
        if sp.simplify(eq) == 0:
            return [row("True for every %s" % v, interp)]
        try:
            ss = sp.solveset(eq, v, sp.S.Reals if periodic else sp.S.Complexes)
        except Exception:
            ss = None
        if ss is sp.S.EmptySet and not periodic:
            return [row("No solution", interp)]
        if ss is not None and not isinstance(ss, sp.ConditionSet) and ss is not sp.S.EmptySet:
            return [row(fmt_set(ss, v), interp)]
        found = []
        for guess in (0, 1, -1, 3, -3, 10, -10, 0.5):
            try:
                val = sp.nsolve(eq, v, guess)
                if not any(abs(val - f) < 1e-9 for f in found):
                    found.append(val)
            except Exception:
                pass
        if found:
            return [row(",  ".join("%s ≈ %s" % (v, dec(f)) for f in sorted(found, key=lambda z: sp.re(z))),
                        interp + "  (numeric)")]
        return [row("No solution found" if not periodic else "No real solution", interp)]

    ugly = any(s.has(sp.CRootOf) for s in sols)
    exact = ["%s = %s" % (v, fmt(s)) for s in sols]
    numeric = any(needs_approx(s) for s in sols)
    approx = ",  ".join("%s ≈ %s" % (v, dec(s)) for s in sols) if numeric else None
    joined = ",  ".join(exact)
    if ugly:
        for k, s in enumerate(sols[:8]):
            rows.append(row("%s ≈ %s" % (v, dec(s)),
                            interp if k == 0 else "Root %d of %d  (numeric)" % (k + 1, len(sols)), dec(s)))
    elif len(joined) <= 64 or len(sols) == 1:
        rows.append(row(joined, interp, joined if len(sols) > 1 else fmt(sols[0])))
        if approx:
            rows.append(row(approx, "Decimal approximation"))
        if approx and len(joined) > 80:
            rows.reverse()
    else:
        if approx:
            rows.append(row(approx, interp + "  (decimal)"))
        for k, s in enumerate(sols[:8]):
            rows.append(row(exact[k], "Exact solution %d of %d" % (k + 1, len(sols)), fmt(s)))
    if periodic:
        try:
            ss = sp.solveset(eq, v, sp.S.Reals)
            if isinstance(ss, (sp.ImageSet, sp.Union)):
                rows.insert(1, row(fmt_set(ss, v), "General real solution  (n ∈ ℤ)"))
        except Exception:
            pass
    return rows


# -------------------------------------------------------------- expressions
def number_rows(val, label, had_decimal=False):
    val = sp.simplify(val) if not is_exact_simple(val) else val
    if val.is_Integer or val.is_Float or not val.is_number or val in (sp.oo, -sp.oo, sp.zoo, sp.nan):
        return [row(fmt(val), label)]
    rows = [row(fmt(val), label), row(dec(val), "Decimal approximation")]
    if rows[0]["t"] == rows[1]["t"]:
        return rows[:1]
    if had_decimal or len(rows[0]["t"]) > 40:
        rows[0]["s"], rows[1]["s"] = "Exact form", label
        rows.reverse()
    return rows


def show(expr, label="Result", had_decimal=False, extras=True):
    if isinstance(expr, sp.MatrixBase):
        rows = [row(fmt(expr), label)]
        if extras and expr.is_square and expr.shape[0] <= 4:
            d = expr.det()
            rows.append(row(fmt(d), "Determinant"))
            if d != 0:
                rows.append(row(fmt(expr.inv()), "Inverse"))
        return rows
    if isinstance(expr, (sp.Sum, sp.Product, sp.Integral, sp.Derivative, sp.Limit)) or expr.has(sp.Sum, sp.Product, sp.Integral, sp.Derivative):
        expr = expr.doit()
    if isinstance(expr, (sp.logic.boolalg.Boolean, sp.Rel)):
        return [row(fmt_bool(expr), label)]
    if expr.is_number or not expr.free_symbols:
        return number_rows(expr, label, had_decimal)

    simp = sp.simplify(expr)
    rows = [row(fmt(simp), label)]
    if not extras:
        return rows
    seen = {rows[0]["t"]}

    def add(e, sub, title=None):
        t = title or fmt(e)
        if t not in seen and len(t) < 200:
            seen.add(t)
            rows.append(row(t, sub))

    syms = sorted(expr.free_symbols, key=symkey)
    for fn, sub in ((sp.expand, "Expanded form"), (sp.factor, "Factored form")):
        try:
            add(fn(expr), sub)
        except Exception:
            pass
    if len(syms) == 1 and not QUICK:
        v = syms[0]
        try:
            r = sp.solve(expr, v)
            if r and not any(s.has(sp.CRootOf) for s in r):
                add(None, "Roots  (expression = 0)", ",  ".join("%s = %s" % (v, fmt(s)) for s in r))
        except Exception:
            pass
        try:
            add(sp.simplify(sp.diff(expr, v)), "Derivative  d/d%s" % v)
        except Exception:
            pass
        try:
            integ = sp.integrate(expr, v)
            if not integ.has(sp.Integral):
                add(None, "Indefinite integral  ∫ d%s" % v, fmt(integ) + " + C")
        except Exception:
            pass
    return rows


ORD = {"first": 1, "second": 2, "third": 3, "fourth": 4, None: 1, "": 1}


def h_deriv(body, var=None, n=1, at=None):
    e, v = parse_with_var(body, var)
    loc = {v.name: v}
    res = sp.simplify(sp.diff(e, v, n))
    label = "d%s/d%s%s  of  %s" % ("^%d" % n if n > 1 else "", v, "^%d" % n if n > 1 else "", fmt(e))
    if at:
        subs = parse_assign(at, v, loc)
        return show(res.subs(subs), label + "  at  " + ", ".join("%s = %s" % (k, fmt(x)) for k, x in subs.items()), extras=False)
    return show(res, label, extras=False)


def parse_assign(text, default_var, loc=None):
    out = {}
    for part in split_top(re.sub(r"\s+and\s+", ",", text)):
        if "=" in part:
            k, val = part.split("=", 1)
            out[sp.Symbol(k.strip())] = P(val, loc)
        else:
            out[default_var] = P(part, loc)
    return out


def h_integral(body, var=None, a=None, b=None):
    """Indefinite:  ∫ f dv  -> F + C   (SymPy: heuristics, Risch, Meijer-G, manual rules).
    Definite:    ∫_a^b f dv -> exact value + decimal; numeric quadrature (mpmath,
    tanh-sinh) when SymPy finds no closed form; improper bounds (±∞) allowed."""
    e, v = parse_with_var(body, var)
    loc = {v.name: v}
    if a is not None:
        lo, hi = P(a, loc), P(b, loc)
        label = "∫ %s d%s  from %s to %s" % (fmt(e), v, fmt(lo), fmt(hi))
        res = sp.integrate(e, (v, lo, hi))
        if res.has(sp.Integral):
            try:
                num = sp.Integral(e, (v, lo, hi)).evalf()
            except Exception:
                num = None
            if num is None or num.has(sp.Integral) or not num.is_number:
                return [row("No closed form or numeric value found", label)]
            return [row(dec(num), label + "  (numeric)")]
        if res in (sp.oo, -sp.oo, sp.zoo):
            return [row(fmt(res), label), row("The integral diverges", "Improper integral", fmt(res))]
        if isinstance(res, sp.Piecewise):
            return [row(fmt(res), label + "  (depends on parameters)")]
        return show(res, label, extras=False)
    res = sp.integrate(e, v)
    if res.has(sp.Integral):
        return [row("No closed form found", "∫ %s d%s  (not elementary / unknown to SymPy)" % (fmt(e), v), "")]
    rows = [row(fmt(res) + " + C", "∫ %s d%s" % (fmt(e), v), fmt(res))]
    if not QUICK:
        try:
            alt = sp.simplify(res)
            if fmt(alt) != fmt(res):
                rows.append(row(fmt(alt) + " + C", "Simplified antiderivative", fmt(alt)))
        except Exception:
            pass
    return rows


def h_limit(body, var, target):
    target = target.strip()
    direction = "+-"
    m = re.fullmatch(r"(.+?)\s*(?:\^?\s*([+-])|from\s+(?:the\s+)?(left|right|above|below))", target)
    if m and m.group(1).strip() not in ("", "+", "-"):
        target = m.group(1)
        direction = m.group(2) or ("-" if m.group(3) in ("left", "below") else "+")
    loc = {var: sp.Symbol(var)}
    e, t = P(body, loc), P(target, loc)
    if t in (sp.oo, -sp.oo):
        direction = "-" if t == sp.oo else "+"
    res = sp.limit(e, loc[var], t, direction)
    side = {"+-": "", "+": "⁺", "-": "⁻"}[direction] if t not in (sp.oo, -sp.oo) else ""
    return show(res, "lim %s→%s%s  of  %s" % (var, fmt(t), side, fmt(e)), extras=False)


def h_sum(kind, body, var, a, b):
    loc = {var: sp.Symbol(var)}
    e, lo, hi = P(body, loc), P(a, loc), P(b, loc)
    prod = kind.startswith("prod")
    res = (sp.product if prod else sp.summation)(e, (loc[var], lo, hi))
    label = "%s of %s  for %s = %s … %s" % ("Product" if prod else "Sum", fmt(e), var, fmt(lo), fmt(hi))
    if res.has(sp.Sum, sp.Product):
        try:
            return [row(dec(res.evalf()), label + "  (numeric)")]
        except Exception:
            return [row("Does not converge / no closed form", label)]
    return show(res, label, extras=False)


def h_range(kind, a, b, step=None):
    """`sum 1 to 100` -> every integer from a to b (inclusive), optionally with a step.
    Uses the closed form of the arithmetic series, so `sum 1 to 10^12` is instant."""
    lo, hi = P(a), P(b)
    st = P(step) if step else sp.Integer(1)
    if lo.free_symbols or hi.free_symbols or st.free_symbols:
        raise Nope("symbolic range")
    if not st.is_number or st == 0:
        raise Nope("bad step")
    lo_i, hi_i = sp.ceiling(lo) if st > 0 else sp.floor(lo), hi
    j = sp.Symbol("j", integer=True, nonnegative=True)
    count = sp.floor((hi_i - lo_i) / st) + 1
    prod = kind.startswith("prod")
    rng = "%s … %s" % (fmt(lo), fmt(hi)) + ("  step %s" % fmt(st) if step else "")
    if count <= 0:
        return [row("1" if prod else "0", "Empty range  %s" % rng)]
    term = lo_i + st * j
    if prod:
        if count > 5000:
            raise Nope("product range too large")
        res = sp.Mul(*[lo_i + st * k for k in range(int(count))])
        return show(res, "Product of every number in %s  (%s terms)" % (rng, fmt(count)), extras=False)
    res = sp.simplify(sp.summation(term, (j, 0, count - 1)))
    return show(res, "Sum of every number in %s  (%s terms)" % (rng, fmt(count)), extras=False)


def h_list(kind, items):
    vals = [P(x) for x in split_top(items)]
    res = sp.Mul(*vals) if kind.startswith("prod") else sp.Add(*vals)
    return show(res, "%s of %d values" % ("Product" if kind.startswith("prod") else "Sum", len(vals)), extras=False)


def h_series(body, var=None, point=None, order=None):
    e, v = parse_with_var(body, var)
    x0 = P(point, {v.name: v}) if point else sp.Integer(0)
    n = int(order) + 1 if order else 6
    res = sp.series(e, v, x0, n)
    return [row(fmt(res).replace("O(", "O("), "Series of %s around %s = %s" % (fmt(e), v, fmt(x0)), fmt(res.removeO()))]


def h_unary(op, body):
    op = op.lower().strip()
    if re.match(r"prime fact|factor", op):
        e = P(body)
        if e.is_Integer:
            f = sp.factorint(e)
            title = " × ".join("%s^%s" % (p, k) if k > 1 else str(p) for p, k in sorted(f.items()))
            return [row(title, "Prime factorization of %s" % fmt(e))]
        return [row(fmt(sp.factor(e)), "Factor  %s" % fmt(e))]
    if op == "expand":
        e = P(body)
        return [row(fmt(sp.expand(e)), "Expand  %s" % fmt(e))]
    if op == "simplify":
        e = P(body)
        return show(sp.simplify(e), "Simplify  %s" % fmt(e), extras=False)
    if op.startswith("partial") or op == "apart":
        e = P(body)
        return [row(fmt(sp.apart(e)), "Partial fractions of %s" % fmt(e))]
    if op.startswith(("roots", "zeros")):
        return do_solve(body)
    e = P(body)
    if not isinstance(e, sp.MatrixBase):
        raise Nope("matrix expected")
    if op.startswith("det"):
        return show(e.det(), "Determinant of %s" % fmt(e), extras=False)
    if op.startswith("inv"):
        return [row(fmt(e.inv()), "Inverse of %s" % fmt(e))]
    if op.startswith("transpose"):
        return [row(fmt(e.T), "Transpose of %s" % fmt(e))]
    if op.startswith("eigen"):
        vals = e.eigenvals()
        return [row(",  ".join("%s%s" % (fmt(k), " (×%d)" % m if m > 1 else "") for k, m in vals.items()),
                    "Eigenvalues of %s" % fmt(e))]
    if op.startswith("rank"):
        return [row(str(e.rank()), "Rank of %s" % fmt(e))]
    raise Nope("unknown")


def h_base(body, base):
    e = P(body)
    if not e.is_Integer:
        raise Nope("integer expected")
    n = int(e)
    b = base.lower()[:3]
    out = {"hex": hex, "bin": bin, "oct": oct}.get(b, str)(n)
    return [row(out, "%s in %s" % (n, {"hex": "hexadecimal", "bin": "binary", "oct": "octal"}.get(b, "decimal")))]


# -------------------------------------------------------------------- units
# `<amount> <unit> to|in|into|as|▸ <unit>` with the Pint library (offline unit registry,
# SI prefixes, plurals, affine temperatures). Pint takes ~0.6 s to load on a desktop, so it
# is imported lazily: warmup() starts a background thread, and the first conversion waits
# for it if it hasn't finished.
_UREG = None
_UREG_LOCK = threading.Lock()
_CONV_SEP = re.compile(r"(?=(\s+(?:to|into|in|as)\s+|\s*[▸▶►]\s*))", re.I)
_UNIT_START = re.compile(r"(?<![A-Za-zµμΩ_°])[A-Za-zµμΩ°]")
_TEMP_NAMES = {"C": "degC", "F": "degF"}


def units():
    global _UREG
    with _UREG_LOCK:
        if _UREG is None:
            import pint
            _UREG = pint.UnitRegistry()
        return _UREG


def preload_units():
    try:
        units()
    except Exception:
        pass


def _unit_text(t):
    t = t.strip()
    for a, b in (("°C", "degC"), ("°F", "degF"), ("ºC", "degC"), ("ºF", "degF"), ("°", " deg"), ("º", " deg"),
                 ("²", "^2"), ("³", "^3"), ("·", "*"), ("×", "*"), ("÷", "/"), ("−", "-"), ("–", "-"), ("Ω", "ohm")):
        t = t.replace(a, b)
    return re.sub(r"\s+", " ", t).strip()


def _amount(U, lhs):
    """'227 kJ/kg' -> (Quantity, amount text, unit text) or None. The amount is any expression
    the calculator understands (2279/1.5, sqrt 2, a stored variable); the unit is the rest."""
    starts = [m.start() for m in _UNIT_START.finditer(lhs)]
    for k in [k for k in starts if k > 0] + [k for k in starts if k == 0]:
        num_t, unit_t = lhs[:k].strip().rstrip("*").strip(), lhs[k:].strip()
        try:
            u = U.parse_units(unit_t)
        except Exception:
            continue
        if num_t:
            try:
                val = P(clean(num_t))
            except Exception:
                continue
            if isinstance(val, sp.MatrixBase) or val.free_symbols or not val.is_number:
                continue
            if val.is_extended_real is False:
                continue
            mag = float(sp.N(val, 17))
        else:
            mag = 1
        return U.Quantity(mag, u), num_t or "1", unit_t
    try:                                          # compound amounts: `5 ft + 3 in to cm`
        q = U.parse_expression(lhs)
        if isinstance(q, U.Quantity) and not q.dimensionless:
            return q, None, lhs
    except Exception:
        pass
    return None


def _is_offset(*us):
    return any(re.search(r"Celsius|Fahrenheit|Rankine|Reaumur|delta_", str(u)) for u in us)


def h_units(src):
    if not _CONV_SEP.search(src):
        return None
    text = _unit_text(src)
    seps = sorted(((m.start(), m.start() + len(m.group(1)), m.group(1).strip().lower()) for m in _CONV_SEP.finditer(text)),
                  key=lambda t: t[2] in ("in", "as"))         # `to` / `into` / ▸ before `in` / `as`
    if not seps:
        return None
    try:
        U = units()
        import pint
    except Exception:
        return None
    for a, b, _ in seps:
        lhs, rhs = text[:a].strip(), text[b:].strip()
        if not lhs or not re.search(r"[A-Za-zµμ]", rhs):
            continue
        try:
            target = U.parse_units(rhs)
        except Exception:
            continue
        got = _amount(U, lhs)
        if got is None:
            continue
        q, num_t, unit_t = got
        try:
            r = q.to(target)
        except pint.DimensionalityError:
            # `100 F to C`: on their own, C and F mean degrees, not coulomb / farad
            if unit_t in _TEMP_NAMES or rhs in _TEMP_NAMES:
                try:
                    q = U.Quantity(q.magnitude, _TEMP_NAMES.get(unit_t, unit_t)) if num_t is not None else q
                    target = U.parse_units(_TEMP_NAMES.get(rhs, rhs))
                    r = q.to(target)
                except Exception:
                    r = None
            else:
                r = None
            if r is None:
                raise Nope("can't convert %s %s to %s %s" % (
                    q.units, q.dimensionality, target, U.Quantity(1, target).dimensionality))
        mag = sp.Float(float(r.magnitude), 17)
        u_out, u_in = format(r.units, "~P") or str(r.units), format(q.units, "~P") or str(q.units)
        shown_in = "%s %s" % (fmt_amount(num_t), u_in) if num_t is not None else lhs
        rows = [row("%s %s" % (dec(mag), u_out), "%s  →  %s" % (shown_in, u_out), dec(mag, 15))]
        if not _is_offset(q.units, target) and num_t not in (None, "1"):
            one = U.Quantity(1, q.units).to(target).magnitude
            rows.append(row("1 %s = %s %s" % (u_in, dec(sp.Float(float(one), 17)), u_out), "Conversion factor",
                            dec(sp.Float(float(one), 17), 15)))
        if dec(mag, 15) != dec(mag):
            rows.append(row("%s %s" % (dec(mag, 15), u_out), "More digits", dec(mag, 15)))
        return rows
    return None


def fmt_amount(t):
    try:
        return fmt(P(clean(t)))
    except Exception:
        return t


# --------------------------------------------------------------- currencies
# `3 uf to clp`, `50000 pesos en dólares`, `3 uf + 200 usd to clp`, `$1000000 to uf`, `2 utm`.
# Rates are not in Pint: they change daily, so the app fetches them (RatesStore.kt) and sends
#   {"source": "findic.cl", "fetched": "<ISO time>",
#    "rates": {"UF": {"v": 41550.02, "d": "2026-12-15"}, "USD": {...}, "EUR": {...}, "UTM": {...}}}
# with every request: CLP per unit, plus the date each value is valid for. CLP itself is 1.
RATES = {}          # code -> (sp.Rational CLP per unit, value date)
RATES_INFO = {}     # source / fetched
_RATES_SRC = None
_CUR_ALIASES = (     # longest first; matched case-insensitively at word boundaries
    ("CLP", r"pesos?\s+chilenos?|pesos?|clp"),
    ("UF", r"unidad(?:es)?\s+de\s+fomento|ufs?"),
    ("USD", r"us\$|d[oó]lar(?:es)?|dollars?|usd"),
    ("EUR", r"euros?|eur|€"),
    ("UTM", r"utms?"),
)
_CUR_RE = re.compile(r"(?<![\w$])(?:%s)(?![\w$])" % "|".join("(?P<%s>%s)" % a for a in _CUR_ALIASES), re.I)
_CUR_SEP = re.compile(r"\s+(?:to|into|in|as|en|a)\s+|\s*[▸▶►→]\s*|\s*->\s*", re.I)
_CUR_DECIMALS = {"CLP": 0, "UF": 2, "USD": 2, "EUR": 2, "UTM": 2}
_STALE_HOURS = 24


def load_rates(js):
    global _RATES_SRC
    js = js or "{}"
    if js == _RATES_SRC:
        return
    RATES.clear()
    RATES_INFO.clear()
    try:
        d = json.loads(js)
        for code, r in (d.get("rates") or {}).items():
            code = str(code).upper()
            if code in _CUR_DECIMALS and code != "CLP":
                v = sp.Rational(str(r["v"]))
                if v > 0:
                    RATES[code] = (v, str(r.get("d", "")))
        RATES_INFO.update({k: str(d[k]) for k in ("source", "fetched") if d.get(k)})
    except Exception:
        RATES.clear()
    if RATES:
        RATES["CLP"] = (sp.Integer(1), "")
    _RATES_SRC = js


def _cur_code(m):
    return next(k for k, v in m.groupdict().items() if v)


def _cur_prep(text):
    """`US$ 20` -> `20 usd`, `$5000` -> `5000 clp` (in Chile a bare $ is pesos)."""
    t = re.sub(r"\bUS\$\s*(\d[\d.]*)", r"\1 usd", text, flags=re.I)
    t = re.sub(r"(?<![\w$])\$\s*(\d[\d.]*)", r"\1 clp", t)
    return t


def _cur_value(text):
    """'3 uf + 200 usd' -> (value in CLP, [codes in order]) or None if text has no currency.
    Each currency word becomes its rate in CLP; the rest is ordinary calculator input."""
    found = []

    def sub(m):
        code = _cur_code(m)
        if m.group(0) in VARS:                   # a stored variable named `uf` wins
            return m.group(0)
        if code not in RATES:
            raise Nope("no rate for %s yet: open the app once with internet to download the rates" % m.group(0))
        found.append(code)
        return " (%s) " % RATES[code][0]

    t = _CUR_RE.sub(sub, text)
    if not found:
        return None
    val = P(clean(t))
    if isinstance(val, sp.MatrixBase) or val.free_symbols or not val.is_number or val.is_extended_real is False:
        raise Nope("the amount in %s must be a number" % text.strip())
    return val, found


def _money(v, code, digits=None):
    """Grouped with thin spaces (never a comma or a dot: both are decimal marks somewhere)."""
    n = _CUR_DECIMALS[code] if digits is None else digits
    if code == "CLP" and digits is None and sp.Rational(round(float(v) * 100), 100) != int(round(float(v))):
        n = 2                                    # 1 UF = 41 550.02 CLP, but 2 UTM = 145 604 CLP
    s = "%.*f" % (n, float(v))
    neg = s.startswith("-")
    whole, _, frac = s.lstrip("-").partition(".")
    whole = re.sub(r"(?<=\d)(?=(\d{3})+$)", " ", whole)
    return "%s%s%s %s" % ("-" if neg else "", whole, "." + frac if frac else "", code)


def _rate_note(codes):
    dates = sorted({RATES[c][1] for c in codes if c != "CLP" and RATES[c][1]})
    src = RATES_INFO.get("source", "")
    return ", ".join(dates) + (" · " + src if src else "")


_RATES_CMD = re.compile(r"\s*(?:(?:exchange\s+)?rates|currenc(?:y|ies)|tasas|indicadores|tipo\s+de\s+cambio)\s*\??\s*", re.I)


def h_currency(src):
    text = _cur_prep(src.strip().rstrip("?").strip())
    if _RATES_CMD.fullmatch(text):
        if not RATES:
            raise Nope("no exchange rates yet: open the app once with internet to download them")
        return [row(_money(RATES[c][0], "CLP"), "1 %s  ·  %s" % (c, _rate_note([c])), dec(RATES[c][0], 15))
                for c in ("UF", "USD", "EUR", "UTM") if c in RATES] + _cur_footer(always=True)
    if not _CUR_RE.search(text):
        return None
    target = None
    for m in _CUR_SEP.finditer(text):
        rhs = text[m.end():].strip()
        codes = [x for x in re.split(r"\s*(?:,|\band\b|\by\b)\s*", rhs) if x]
        ms = [_CUR_RE.fullmatch(c) for c in codes]
        if codes and all(ms):
            target, text = list(dict.fromkeys(_cur_code(x) for x in ms)), text[:m.start()].strip()
            break
    if not RATES:
        raise Nope("no exchange rates yet: open the app once with internet to download them")
    if not _CUR_RE.search(text):
        return None if target is None else _cur_plain(text, target)
    try:
        got = _cur_value(text)
    except Nope:
        raise
    except Exception:
        if target is None:
            return None                         # not a conversion after all: let the rest try it
        raise Nope("can't read the amount in %s" % text)
    if got is None:
        return None
    clp, found = got
    if target is None:                          # `3 uf` alone: show it in pesos (pesos: in UF and USD)
        if set(found) == {"CLP"}:
            target = [c for c in ("UF", "USD", "UTM") if c in RATES]
        else:
            target = ["CLP"] + [c for c in ("USD", "UF") if c in RATES and c not in found][:1]
    return _cur_rows(clp, text, found, target)


def _cur_footer(always=False):
    """A warning row when the rates are old (the phone has been offline), or always for `rates`."""
    fetched = RATES_INFO.get("fetched")
    if not fetched or QUICK:
        return []
    import datetime
    try:
        t = datetime.datetime.fromisoformat(fetched.replace("Z", "+00:00"))
        hours = (datetime.datetime.now(datetime.timezone.utc) - t).total_seconds() / 3600
    except Exception:
        hours = 0
    if not always and hours < _STALE_HOURS:
        return []
    local = t.astimezone().strftime("%Y-%m-%d %H:%M") if hours else fetched
    return [row(("Rates downloaded %s" if hours < _STALE_HOURS else "Offline: rates from %s") % local,
                "From %s; they refresh when the app opens with internet" % RATES_INFO.get("source", "the rates API"), "")]


def _cur_plain(text, target):
    """`5000 to usd`: a bare number converted to a currency is taken as pesos."""
    try:
        v = P(clean(text))
    except Exception:
        raise Nope("can't read the amount in %s" % text)
    if isinstance(v, sp.MatrixBase) or v.free_symbols or not v.is_number or v.is_extended_real is False:
        raise Nope("the amount %s must be a number" % text)
    return _cur_rows(v, text, ["CLP"], target)


def _cur_rows(clp, shown, found, target):
    rows = []
    for k, code in enumerate(target):
        if code not in RATES:
            raise Nope("no rate for %s yet" % code)
        v = clp / RATES[code][0]
        exact = dec(sp.Float(sp.N(v, 20), 17), 15)
        sub = "%s  →  %s  ·  %s" % (shown, code, _rate_note(found + [code])) if k == 0 else "%s  ·  %s" % (code, _rate_note([code]))
        rows.append(row(_money(v, code), sub, exact))
    single = list(dict.fromkeys(c for c in found if c not in target))
    if len(target) == 1 and len(single) == 1:   # the rate, stronger unit first: `1 UF = 41 550.02 CLP`
        a, b = single[0], target[0]
        if RATES[a][0] < RATES[b][0]:
            a, b = b, a
        r = RATES[a][0] / RATES[b][0]
        rows.append(row("1 %s = %s" % (a, _money(r, b, 2 if r >= 1 else 4)), "Rate on %s" % _rate_note([a, b]),
                        dec(sp.Float(sp.N(r, 20), 17), 15)))
    return rows + _cur_footer()


I = re.I

def interpret(s, raw, src=None):
    """s: cleaned input; raw: as typed; src: before clean() (unit names must not be rewritten)."""
    had_decimal = bool(re.search(r"\d\.\d", s))
    fm = lambda pat: re.fullmatch(pat, s, I)

    SUMK = r"(sum|summation|product|prod)"
    TO = r"\s*(?:\.\.|\s+to\s+)\s*"
    # sum f from n=a to b   |  sum f for n = a..b
    m = fm(SUMK + r"\s+(?:of\s+)?(.+?),?\s+(?:from|for)\s+([a-zΑ-Ωα-ωϑϕϵ])\s*=\s*(.+?)" + TO + r"(.+)")
    if m:
        return h_sum(m.group(1).lower(), m.group(2), m.group(3), m.group(4), m.group(5))
    # sum f, n, a, b   (Maxima / Wolfram-like argument order)
    m = fm(SUMK + r"\s+(?:of\s+)?(.+?),\s*([a-zΑ-Ωα-ωϑϕϵ])\s*,\s*(.+?)\s*,\s*(.+)")
    if m:
        return h_sum(m.group(1).lower(), m.group(2), m.group(3), m.group(4), m.group(5))
    # sum 1 to 100  |  sum of all numbers between 1 and 100  |  sum 1..99 step 2
    m = fm(SUMK + r"\s+(?:of\s+)?(?:all\s+)?(?:the\s+)?(?:(?:whole\s+|natural\s+)?(?:numbers|integers)\s+)?"
                  r"(?:from\s+|between\s+)?([^a-z,]+?)\s*(?:\.\.|\s(?:to|and)\s)\s*([^a-z,]+?)(?:\s+step\s+([^a-z]+))?")
    if m:
        return h_range(m.group(1).lower(), m.group(2), m.group(3), m.group(4))
    # sum k^2 from 1 to 10   (variable inferred from the expression)
    m = fm(SUMK + r"\s+(?:of\s+)?(.+?),?\s+(?:from|for|over)\s+(.+?)" + TO + r"(.+)")
    if m:
        e = P(m.group(2), subst=False)
        return h_sum(m.group(1).lower(), m.group(2), str(pick(e)), m.group(3), m.group(4))
    # sum 1, 2, 3, 4   |  sum [1, 2, 3]
    m = fm(SUMK + r"\s+(?:of\s+)?\[?\s*([^\[\]]+?,[^\[\]]+?)\s*\]?")
    if m:
        return h_list(m.group(1).lower(), m.group(2))
    m = fm(r"(?:solve\s+)?(.+?)[,;]?\s+(?:solve\s+)?for\s+([a-zΑ-Ωα-ωϑϕϵ]\w*(?:\s*(?:,|and)\s*[a-zΑ-Ωα-ωϑϕϵ]\w*)*)")
    if m:
        return do_solve(m.group(1), m.group(2))
    m = fm(r"solve\s+(.+)")
    if m:
        return do_solve(m.group(1))
    m = fm(r"d(?:\^(\d+))?/d([a-zΑ-Ωα-ωϑϕϵ])(?:\^\d+)?\s*(?:of\s+)?(.+)")
    if m:
        return h_deriv(m.group(3), m.group(2), int(m.group(1) or 1))
    m = fm(r"(?:(first|second|third|fourth|\d+)(?:st|nd|rd|th)?\s+)?(?:partial\s+)?(?:derivative|differentiate|diff|derive)\s+(?:of\s+)?(.+?)"
           r"(?:\s+(?:with\s+respect\s+to|wrt)\s+([a-zΑ-Ωα-ωϑϕϵ]))?(?:\s+(?:at|when|where)\s+(.+))?")
    if m:
        n = m.group(1)
        n = int(n) if n and n.isdigit() else ORD.get(n and n.lower(), 1)
        return h_deriv(m.group(2), m.group(3), n, m.group(4))
    INT = r"(?:definite\s+|indefinite\s+)?(?:integrate|integral|antiderivative|int)"
    DV = r"(?:(?:\s+|(?<=[\d)]))d([a-zΑ-Ωα-ωϑϕϵ]))?"
    # int_0^1 x^2 dx   |  int_(0)^(pi) sin x
    m = fm(INT + r"_\s*(\([^()]*\)|[^\s^]+)\s*\^\s*(\([^()]*\)|[^\s(]+)\s+(?:of\s+)?(.+?)" + DV)
    if m:
        return h_integral(m.group(3), m.group(4), m.group(1), m.group(2))
    # int f, x   |  int f, x, a, b
    m = fm(INT + r"\s+(?:of\s+)?(.+?),\s*([a-zΑ-Ωα-ωϑϕϵ])(?:\s*,\s*(.+?)\s*,\s*(.+))?")
    if m:
        return h_integral(m.group(1), m.group(2), m.group(3), m.group(4))
    # int f [dx] [wrt x] [from [x=]a to b | over a..b | x=a..b]
    m = fm(INT + r"\s+(?:of\s+)?(.+?)" + DV + r"(?:\s+(?:with\s+respect\s+to|wrt)\s+([a-zΑ-Ωα-ωϑϕϵ]))?"
           r"(?:,?\s+(?:from|for|over)\s+(?:([a-zΑ-Ωα-ωϑϕϵ])\s*=\s*)?(.+?)" + TO + r"(.+)"
           r"|,?\s+([a-zΑ-Ωα-ωϑϕϵ])\s*=\s*(.+?)\s*\.\.\s*(.+))?")
    if m:
        var = m.group(2) or m.group(3) or m.group(4) or m.group(7)
        a, b = (m.group(5), m.group(6)) if m.group(5) is not None else (m.group(8), m.group(9))
        return h_integral(m.group(1), var, a, b)
    m = fm(r"lim(?:it)?\s+(?:of\s+)?(.+?),?\s+as\s+([a-zΑ-Ωα-ωϑϕϵ])\s*(?:->|to|approaches|goes\s+to|tends\s+to)\s*(.+)")
    if m:
        return h_limit(m.group(1), m.group(2), m.group(3))
    m = fm(r"lim(?:it)?\s+(?:as\s+)?([a-zΑ-Ωα-ωϑϕϵ])\s*(?:->|to|approaches)\s*(\S+?)\s*(?:,|:|\s)\s*(?:of\s+)?(.+)")
    if m:
        return h_limit(m.group(3), m.group(1), m.group(2))
    m = fm(r"(?:taylor|maclaurin|power\s+series|series)(?:\s+series)?(?:\s+expansion)?\s+(?:of\s+)?(.+?)"
           r"(?:\s+(?:at|around|about)\s+(?:([a-zΑ-Ωα-ωϑϕϵ])\s*=\s*)?(.+?))?(?:,?\s+(?:to\s+)?order\s+(\d+))?")
    if m:
        return h_series(m.group(1), m.group(2), m.group(3), m.group(4))
    m = fm(r"is\s+(.+?)\s+(?:a\s+)?prime(?:\s+number)?")
    if m:
        e = P(m.group(1))
        return [row("Yes" if sp.isprime(e) else "No", "Is %s a prime number?" % fmt(e))]
    m = fm(r"(prime\s+factor(?:s|ization)?|factori[sz]e|factor|expand|simplify|partial\s+fractions?|apart|roots|zeros|"
           r"det|determinant|inverse|inv|transpose|eigenvalues|rank)\s+(?:of\s+)?(.+)")
    if m:
        return h_unary(m.group(1), m.group(2))
    m = fm(r"(hex|bin|binary|oct|octal)\s+(.+)")
    if m:
        return h_base(m.group(2), m.group(1))
    m = fm(r"(.+?)\s+(?:in|to|as)\s+(hex|hexadecimal|binary|bin|octal|oct|decimal)")
    if m:
        return h_base(m.group(1), m.group(2))
    m = fm(r"(.+?),?\s+(?:to|with|rounded\s+to)\s+(\d+)\s+(?:decimals|decimal\s+places|places)")
    if m:
        e = P(m.group(1))
        return show(Round(e, int(m.group(2))), "%s rounded to %s decimal places" % (fmt(e), m.group(2)), extras=False)
    m = fm(r"(.+?)\s+(?:to|with)\s+(\d+)\s+(?:significant\s+)?digits") or None
    m2 = fm(r"(\d+)\s+digits\s+of\s+(.+)")
    if m or m2:
        body, n = (m.group(1), m.group(2)) if m else (m2.group(2), m2.group(1))
        e = P(body)
        return [row(sp.sstr(sp.N(e, min(int(n), 2000))), "%s to %s digits" % (fmt(e), n))]
    m = fm(r"(?:n|numeric|approx|approximate)\s+(.+)")
    if m:
        e = P(m.group(1))
        return [row(dec(e, 15), "Numeric value of %s" % fmt(e))]
    # `f where x = 2`, and the TI-Nspire "with" operator `f | x = 2`: a value for this line only
    m = (fm(r"(.+?),?\s+(?:where|when|at|with|if|for)\s+([a-zΑ-Ωα-ωϑϕϵ]\w*\s*=.+)")
         or fm(r"(.+?)\s*\|\s*([a-zΑ-Ωα-ωϑϕϵ]\w*\s*=.+)"))
    if m:
        subs = parse_assign(m.group(2), None)
        e = P(m.group(1), {k.name: k for k in subs})
        return show(e.subs(subs), "%s  where  %s" % (fmt(e), ", ".join("%s = %s" % (k, fmt(x)) for k, x in subs.items())),
                    had_decimal, extras=False)

    # `3 uf to clp`, `50000 pesos en dólares`: currencies use the app's downloaded rates
    rows = h_currency(src if src is not None else s)
    if rows:
        return rows

    # `1 mm to in`, `227 kJ/kg to kcal/kg`: only tried when no command matched
    rows = h_units(src if src is not None else s)
    if rows:
        return rows

    # a command word that no handler accepted means the input is incomplete
    m = re.match(r"(solve|int|integrate|integral|antiderivative|sum|summation|prod|product|lim|limit|"
                 r"derivative|differentiate|diff|factor|expand|simplify|taylor|series|det|inverse)\b(?!\s*\()", s, I)
    if m:
        raise Nope("incomplete '%s' command, see Syntax help" % m.group(1).lower())

    # default: equation(s)/inequalities -> solve, otherwise evaluate
    parts = split_top(s)
    if any(REL.search(p) for p in parts):
        return do_solve(s)
    return show(P(s), "Result", had_decimal)


def plausible(raw, s):
    """Global (no keyword) mode: only answer things that really look like math."""
    if len(s.replace(" ", "")) < 2 or not _ALLOWED.fullmatch(s.replace("->", " ")):
        return False
    words = re.findall(r"[A-Za-z_]+", s)
    is_cmd = bool(COMMANDS.match(raw.strip()))
    unknown = [w for w in words if len(w) > 1 and w.lower() not in MATH_WORDS and w.lower() not in NL_WORDS]
    has_op = bool(re.search(r"[=+\-*/^()!%<>|]", s))
    if any(len(w) > 3 for w in unknown):
        return False
    if unknown and not re.search(r"[=+*/^(]", s):
        return False
    if is_cmd:
        return len(words) > 1 or bool(re.search(r"\d", s))
    if not has_op:
        # bare words/numbers: only pure constants & functions like "2 pi", "sqrt 2"
        return bool(words) and all(w.lower() in MATH_WORDS and len(w) > 1 for w in words)
    return True


def squash(t):
    return re.sub(r"[\s*]", "", t).lower()


STORE = None       # set by h_define / h_delvar; evaluate_json returns it to the app


def h_define(name, params, body, raw):
    """`a := 2`, `f(x) := x^2 + 1`, `define g(t) = t/2`, `f[x_] := x^2` (Wolfram)."""
    global STORE
    ps = [p.strip().rstrip("_") for p in params.split(",")] if params else []
    for n in [name] + ps:
        if reserved(n):
            raise Nope("'%s' is a built-in name: pick another one" % n)
    if len(set(ps)) != len(ps) or name in ps:
        raise Nope("A name is repeated in the definition")
    text = clean(wolfram(latex(body)))
    loc = {p: sp.Symbol(p) for p in ps}
    try:
        val = P(text, loc)
    except Exception:
        if ps:
            raise
        res = interpret(text, body, body)          # a := int x^2 from 0 to 1,  r := solve 2r = 3
        if not res or not res[0].get("c"):
            raise Nope("That has no single value to store")
        try:
            val = P(clean(res[0]["c"]))
        except Exception:
            raise Nope("'%s' can't be stored as a value" % res[0]["t"])
    if isinstance(val, sp.MatrixBase) and ps:
        raise Nope("A function must give a number or an expression")
    syms = val.free_symbols | {f.func for f in (val.atoms(sp.core.function.AppliedUndef) if hasattr(val, "atoms") else ())}
    if any(getattr(x, "name", str(x)) == name for x in syms):
        raise Nope("%s can't be defined in terms of itself (it has no value yet)" % name)
    stored = "Matrix(%s)" % sp.sstr(val.tolist()) if isinstance(val, sp.MatrixBase) else sp.sstr(val)
    try:
        _parse_stored(stored, ps)
    except Exception:
        raise Nope("This value can't be stored")
    shown = fmt(val)
    head = "%s(%s)" % (name, ", ".join(ps)) if ps else name
    STORE = {"set": {"name": name, "params": ps, "value": stored, "shown": shown}}
    what = "function" if ps else ("redefined" if name in VARS else "variable")
    sub = ("Enter stores %s" % head) if QUICK else ("%s := …  %s" % (head, "stored until you delete it (delvar %s)" % name))
    if ps:
        return [row("%s = %s" % (head, shown), sub, shown)]
    if isinstance(val, sp.MatrixBase) or not val.is_number:
        return [row(shown, sub)]
    rows = number_rows(val, sub)
    if what == "redefined" and not QUICK:
        rows.append(row(fmt(VARS[name]), "Previous value of %s" % name))
    return rows


def h_delvar(cmd, names_text):
    """`delvar a, f` (TI-Nspire), `clear a` / `clear all` / `clearvars` (MATLAB)."""
    global STORE
    names = [n for n in re.split(r"[\s,\[\]()]+", names_text.strip()) if n]
    everything = (not names and cmd.lower() in ("clear", "clearvars")) or [n.lower() for n in names] == ["all"]
    defined = list(VARS) + list(FUNCS)
    if everything:
        if not defined:
            return [row("Nothing to delete", "No variables or functions are defined")]
        STORE = {"clear": True}
        return [row("Delete all %d definitions" % len(defined) if QUICK else "Deleted all %d definitions" % len(defined),
                    ", ".join(defined), "")]
    if not names:
        raise Nope("Write the names to delete, e.g. delvar a, f")
    missing = [n for n in names if n not in VARS and n not in FUNCS]
    if missing:
        raise Nope("%s %s not defined" % (", ".join(missing), "is" if len(missing) == 1 else "are"))
    STORE = {"del": names}
    return [row(("Delete " if QUICK else "Deleted ") + ", ".join(names),
                "Enter deletes them" if QUICK else "Variables", "")]


def evaluate_full(text, strict=False, ans=""):
    """-> (ok, rows). `ans` is the copy value of the previous result."""
    raw = text.strip()
    if not raw:
        return True, []
    try:
        src = raw
        if re.search(r"\bans\b", src):
            if not ans:
                return False, [row("No previous answer", "`ans` refers to the last result in your history", raw)]
            src = re.sub(r"\bans\b", "(%s)" % ans, src)
        if not strict:
            m = _DEFINE.fullmatch(src) or _DEFINE_TI.fullmatch(src)
            if m:
                return True, h_define(m.group(1), m.group(2), m.group(3), raw)
            if ":=" in src:
                raise Nope("Write  name := value  (a := 2)  or  f(x) := expression")
            m = _DELVAR.fullmatch(src)
            if m:
                return True, h_delvar(m.group(1), m.group(2))
        s = clean(wolfram(latex(src)))
    except Nope as exc:
        return False, [row("Couldn't interpret that", str(exc)[:120], raw)]
    except Exception as exc:
        return False, [row("Couldn't interpret that", "%s: %s" % (type(exc).__name__, str(exc)[:120]), raw)]
    if strict and not plausible(raw, s):
        return True, []
    try:
        rows = interpret(s, raw, src)
    except RecursionError:
        return False, [row("Too complex", "The expression is nested too deeply", raw)]
    except Exception as exc:
        if strict:
            return True, []
        msg = str(exc).splitlines()[0][:120] if str(exc) else ""
        if isinstance(exc, Nope):
            return False, [row("Couldn't interpret that", msg.capitalize(), raw)]
        return False, [row("Couldn't interpret that", "%s%s" % (type(exc).__name__, ": " + msg if msg else ""), raw)]
    rows = [r for r in rows if r and r.get("t")]
    if strict and len(rows) == 1 and squash(rows[0]["t"]) in (squash(raw), squash(pretty(s))):
        return True, []
    return True, rows[:10]


def evaluate(text, strict=False, ans=""):
    return evaluate_full(text, strict, ans)[1]


QUICK = False


def evaluate_json(text, ans="", quick=False, defs="[]", rates="{}"):
    """Bridge for Kotlin (Chaquopy). Always returns a JSON string, never raises."""
    global QUICK, STORE
    t0 = time.perf_counter()
    QUICK, STORE = bool(quick), None
    try:
        load_defs(str(defs or "[]"))
        load_rates(str(rates or "{}"))
        ok, rows = evaluate_full(str(text), False, str(ans or ""))
    except BaseException as exc:  # noqa: B902 - nothing may escape into the JVM
        ok, rows = False, [row("Engine error", "%s: %s" % (type(exc).__name__, str(exc)[:120]), str(text))]
    finally:
        QUICK = False
    rows = [{"t": str(r["t"]), "s": str(r.get("s", "")), "c": str(r.get("c", r["t"]))} for r in rows]
    out = {"ok": ok, "rows": rows, "ms": int((time.perf_counter() - t0) * 1000)}
    if ok and STORE:
        out["store"] = STORE
    STORE = None
    return json.dumps(out, ensure_ascii=False)


def warmup():
    """Import + exercise the hot paths once so the first real query is fast. The unit
    registry (Pint) loads in the background, so it doesn't delay "ready"."""
    for q in ("1+1", "x^2 = 4", "int x^2", "d/dx sin x"):
        evaluate_full(q)
    threading.Thread(target=preload_units, name="units-preload", daemon=True).start()
    return "ready"


if __name__ == "__main__":
    for q in sys.argv[1:]:
        print(">>", q)
        for r in evaluate(q, False):
            print("   %-50s | %s" % (r["t"], r["s"]))
