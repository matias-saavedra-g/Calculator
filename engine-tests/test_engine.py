"""Desktop test-suite for app/src/main/python/calc_engine.py.

Run (CPython 3.14 with sympy==1.14.0, mpmath==1.3.0 and pint==0.26.2 installed):
    python engine-tests/test_engine.py            # assertions + summary
    python engine-tests/test_engine.py -v         # also print every result row
"""
import io
import json
import os
import sys
import time

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8")
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "app", "src", "main", "python"))
sys.dont_write_bytecode = True   # keep app/src/main/python free of __pycache__
import calc_engine as E  # noqa: E402

VERBOSE = "-v" in sys.argv

# (query, substring expected in the FIRST row title)   -- None = just must not crash
CASES = [
    # ---- plain arithmetic / numbers
    ("2+2", "4"), ("1/3 + 1/6", "1/2"), ("2^10", "1024"), ("5!", "120"), ("sqrt(2)", "sqrt(2)"),
    ("15% of 200", "30"), ("0.1 + 0.2", "0.3"), ("10 mod 3", "1"), ("e^(i pi)", "-1"),
    ("(3+4i)(1-2i)", "11 - 2i"), ("log(8, 2)", "3"), ("ln e^3", "3"), ("|−5| + 2", "7"),
    ("what is 3 times 4 plus 2", "14"), ("255 in hex", "0xff"), ("pi to 30 digits", "3.14159265358979323846264338328"),
    # ---- solve
    ("2x + 2 = 0", "x = -1"), ("solve x^2 - 4 = 0", "x = -2,  x = 2"), ("solve x^2 = 4 for x", "x = -2"),
    ("x^2 + y^2 = 25, x - y = 1", "="), ("x^2 < 4", "-2 < x < 2"), ("solve 2^x = 1024", "x = 10"),
    ("3x + 2y = 12, x - y = 1", "x = 14/5"), ("sin(x) = 1/2", "x = π/6"),
    # ---- integrals: indefinite
    ("int x^2", "x^3/3 + C"), ("integrate x^2", "x^3/3 + C"), ("int sin x", "-cos(x) + C"),
    ("int x e^x dx", "+ C"), ("int 1/x", "log(x) + C"), ("int e^(-x^2)", "erf"),
    ("int x*y dy", "x*y^2/2 + C"), ("integral of 1/(1+x^2)", "atan(x) + C"),
    ("int x^2, x", "x^3/3 + C"),
    # ---- integrals: definite / improper / numeric
    ("int x^2 from 0 to 1", "1/3"), ("integrate x^2 dx from 0 to 1", "1/3"),
    ("int_0^1 x^2 dx", "1/3"), ("int_0^pi sin x", "2"), ("int_(0)^(pi/2) cos(x) dx", "1"),
    ("int x^2, x, 0, 3", "9"), ("int x^2 x=0..3", "9"), ("int x^2 from x=0 to 3", "9"),
    ("integral of e^(-x^2) from -infinity to infinity", "sqrt(π)"),
    ("int 1/x from 1 to oo", "∞"), ("int 1/x^2 from 1 to oo", "1"),
    ("int sin(x)/x from 0 to oo", "π/2"), ("int x^x from 0 to 1", "0.78343"),
    # ---- sums
    ("sum 1 to 100", "5050"), ("sum 1..100", "5050"), ("sum from 1 to 100", "5050"),
    ("sum of all numbers between 1 and 100", "5050"), ("sum 1 to 99 step 2", "2500"),
    ("sum 1 to 10^9", "500000000500000000"), ("sum -5 to 5", "0"), ("sum 10 to 1", "0"),
    ("sum i for i = 1 to 100", "5050"), ("sum of 1/n^2 from n=1 to infinity", "π^2/6"),
    ("sum k^2 from 1 to 10", "385"), ("sum k^2, k, 1, 10", "385"), ("sum n from n=1..10", "55"),
    ("sum 1, 2, 3, 4", "10"), ("sum [1, 2, 3]", "6"), ("prod 1 to 5", "120"),
    ("product of k from k=1 to 5", "120"), ("sum 1/2^n from n=0 to oo", "2"),
    # ---- derivatives / limits / series / algebra
    ("derivative of sin(x)^2", "sin(2x)"), ("d/dx x^3 e^x", "exp(x)"), ("second derivative of x^4 wrt x", "12x^2"),
    ("derivative of x^2 at x=3", "6"), ("limit of sin(x)/x as x->0", "1"), ("lim x->oo (1+1/x)^x", "e"),
    ("limit of 1/x as x -> 0+", "∞"), ("taylor series of cos(x)", "x^4/24"), ("factor x^2 - 1", "(x - 1)*(x + 1)"),
    ("factor 360", "2^3 × 3^2 × 5"), ("expand (x+1)^3", "x^3 + 3x^2 + 3x + 1"),
    ("simplify sin(x)^2 + cos(x)^2", "1"), ("partial fractions 1/(x^2-1)", "1/(2(x - 1))"),
    ("is 97 prime", "Yes"), ("det [[1,2],[3,4]]", "-2"), ("inverse of [[1,2],[3,4]]", "[[-2, 1]"),
    ("eigenvalues of [[2,0],[0,3]]", "2"),
    # ---- Wolfram Language syntax
    ("Integrate[x^2, x]", "x^3/3 + C"), ("Integrate[Sin[x]^2, {x, 0, Pi}]", "π/2"),
    ("D[x^3, x]", "3x^2"), ("D[Sin[x], {x, 2}]", "-sin(x)"), ("Solve[x^2 == 4, x]", "x = -2"),
    ("Solve[{x + y == 3, x - y == 1}, {x, y}]", "x = 2,  y = 1"), ("Sum[k, {k, 1, 100}]", "5050"),
    ("Sum[1/n^2, {n, 1, Infinity}]", "π^2/6"), ("Limit[Sin[x]/x, x -> 0]", "1"),
    ("Factor[x^2 - 1]", "(x - 1)*(x + 1)"), ("Expand[(x + 1)^2]", "x^2 + 2x + 1"),
    ("N[Pi, 20]", "3.1415926535897932385"), ("N[Sqrt[2]]", "1.41421356237"), ("PrimeQ[97]", "Yes"),
    ("FactorInteger[360]", "2^3 × 3^2 × 5"), ("Det[{{1, 2}, {3, 4}}]", "-2"),
    ("Series[Exp[x], {x, 0, 3}]", "x^3/6"), ("1 + Integrate[x, {x, 0, 2}]", "3"), ("Sqrt[16] + Sin[0]", "4"),
    ("Product[k, {k, 1, 5}]", "120"),
    # ---- phone-friendly function application
    ("sinx", "sin(x)"), ("int sinx", "-cos(x) + C"), ("d/dx lnx", "1/x"), ("cos2x", "cos(2x)"),
    ("sinhx", "sinh(x)"), ("sinh(1)", "sinh(1)"), ("int x sinx dx", "+ C"), ("sinx + cosx", "sin(x) + cos(x)"),
    ("sqrtx", "sqrt(x)"), ("x + sin(x)", "x + sin(x)"),
    # ---- unicode input
    ("∫ x^2", "x^3/3 + C"), ("√16", "4"), ("2×3÷4", "3/2"),
    # ---- Greek letters as variables
    ("solve 2θ - π = 0", "θ = π/2"), ("solve α^2 = 9 for α", "α = -3"), ("d/dθ sin(θ)^2", "sin(2θ)"),
    ("int cos θ dθ", "sin(θ) + C"), ("sinθ", "sin(θ)"), ("α + α", "2α"), ("lim θ->0 sin(θ)/θ", "1"),
    ("β + 1", "β + 1"), ("Γ = 2Ω", "Γ = 2Ω"), ("λ^2 - 4 = 0", "λ = -2"),
    # ---- LaTeX
    (r"\frac{1}{2} + \frac{1}{3}", "5/6"), (r"\sqrt{16}", "4"), (r"\sqrt[3]{27}", "3"), (r"2^{10}", "1024"),
    (r"x^{2} - 4 = 0", "x = -2"), (r"e^{i\pi}", "-1"), (r"\left( \frac{1}{2} \right)^{2}", "1/4"),
    (r"\int x^2\,dx", "x^3/3 + C"), (r"\int_0^1 x^2 \, dx", "1/3"), (r"\int_{0}^{\pi} \sin x \, dx", "2"),
    (r"\int_{-\infty}^{\infty} e^{-x^2} \mathrm{d}x", "sqrt(π)"), (r"\int_0^{\pi/2} \cos\theta \, d\theta", "1"),
    (r"1 + \int_0^2 x\,dx", "3"), (r"\int_0^1 x\,dx + 1", "3/2"),
    (r"\sum_{n=1}^{\infty} \frac{1}{n^2}", "π^2/6"), (r"\sum_{k=1}^{10} k^2", "385"), (r"\prod_{k=1}^{5} k", "120"),
    (r"2\sum_{k=1}^{3} k", "12"),
    (r"\lim_{x \to 0} \frac{\sin x}{x}", "1"), (r"\lim_{x\to\infty} \left(1 + \frac{1}{x}\right)^x", "e"),
    (r"\lim_{x \to 0^+} \frac{1}{x}", "∞"),
    (r"\frac{d}{dx} x^3", "3x^2"), (r"\frac{d^2}{dx^2} x^4", "12x^2"), (r"\frac{\partial}{\partial y} x y^2", "2x*y"),
    (r"\sin^2 x + \cos^2 x", "1"), (r"\ln e^{3}", "3"), (r"\log_{2} 8", "3"), (r"\log_3(81)", "4"),
    (r"\binom{5}{2}", "10"), (r"3 \cdot 4 \times 2", "24"), (r"6 \div 4", "3/2"), (r"\left| -5 \right|", "5"),
    (r"x^2 \leq 4", "-2 ≤ x ≤ 2"), (r"\alpha^2 = 4", "α = -2"), (r"\begin{vmatrix} 1 & 2 \\ 3 & 4 \end{vmatrix}", "-2"),
    (r"\det \begin{pmatrix} 1 & 2 \\ 3 & 4 \end{pmatrix}", "-2"), (r"\text{factor } x^2 - 1", "(x - 1)*(x + 1)"),
    (r"$\frac{3}{4}$", "3/4"), (r"\[ \sqrt{2}^{2} \]", "2"), (r"\lfloor 3.7 \rfloor", "3"), (r"90^\circ", "π/2"),
    (r"\sin{\frac{\pi}{6}}", "1/2"), (r"x_{1} + x_{1}", "2x_1"),
    # ---- round(x, n): ties away from zero, exact (not banker's rounding, not binary floats)
    ("round(2279/1.5, 3)", "1519.333"), ("round(2.5)", "3"), ("round(-2.5)", "-3"), ("round(0.125, 2)", "0.13"),
    ("round(pi, 10)", "3.1415926536"), ("round(10^20/3, 2)", "33333333333333333333.33"),
    ("round(1234.5, -2)", "1200"), ("round(x, 2) where x = 1/3", "0.33"), ("Round[2.567, 1]", "2.6"),
    ("2279/1.5 to 3 decimals", "1519.333"), ("1/7 rounded to 4 decimal places", "0.1429"),
    # ---- TI-Nspire "with" operator: a value for this line only
    ("x^2 + 1 | x = 5", "26"), ("|x - 7| | x = 2", "5"),
    # ---- unit conversion (Pint)
    ("1 mm to in", "0.03937007874 in"), ("227 kJ/kg to kcal/kg", "54.2543021 kcal/kg"),
    ("227 kilojoules per kilogram to kilocalories per kilogram", "54.2543021 kcal/kg"),
    ("100 °C to °F", "212 °F"), ("100 C to F", "212 °F"), ("-40 F to C", "-40 °C"), ("300 K to C", "26.85 °C"),
    ("5 in to cm", "12.7 cm"), ("5 in in cm", "12.7 cm"), ("60 mph to km/h", "96.56064 km/h"),
    ("2279/1.5 kJ to kcal", "363.1293818 kcal"), ("mm to in", "0.03937007874 in"), ("3 µm to nm", "3000 nm"),
    ("5 ft + 3 in to cm", "160.02 cm"), ("90° to rad", "1.570796327 rad"), ("1 kWh to MJ", "3.6 MJ"),
    ("sqrt(2) m to ft", "4.639808276 ft"), ("20 m² to ft²", "215.2782083 ft²"), ("50 km/h ▸ m/s", "13.88888889 m/s"),
    ("1 m into ft", "3.280839895 ft"), ("1 GiB to MB", "1073.741824 MB"),
    # ---- `to` / `in` that are NOT unit conversions keep their meaning
    ("255 in hex", "0xff"), ("lim x to 0 sin(x)/x", "1"),
]

# Things that must FAIL gracefully (ok == False, no exception)
BAD = ["garbage (((", "int", "sum", "Integrate[x^2", "ans + 1",
       r"\frac{1}{", r"\foo x", r"\sum x", r"\lim x", r"\int_0 x dx", "1 & 2",
       "1 mm to kg", "round(2, 1/2)", "x :=", "pi := 3", "in := 2", "z := z + 1", "delvar", "delvar nothere"]


def first(q, ans="", defs="[]", quick=False):
    data = json.loads(E.evaluate_json(q, ans, quick, defs))
    return data


# Stored definitions (`:=`). Each step: (input, substring of the first row title or None,
# expected "store" change: "set" / "del" / "clear" / None). The app applies the change after
# Enter and sends the list back with the next request; apply() plays that part here.
SESSION = [
    ("a := 3", "3", "set"), ("solve a x = 6", "x = 2", None), ("a^2 + 1", "10", None),
    ("x := 2", "2", "set"), ("x^2 + 1", "5", None),
    ("int x^2", "x^3/3 + C", None),            # the variable of an integral is never replaced
    ("d/dx x^3", "3x^2", None), ("solve x^2 = 4", "x = -2,  x = 2", None),
    ("x^2 where x = 5", "25", None), ("x^2 | x = 5", "25", None),
    ("f(x) := x^2 + a", "f(x) = x^2 + 3", "set"), ("f(4)", "19", None), ("f(t)", "t^2 + 3", None),
    ("g(x, y) := x y", "g(x, y) = x*y", "set"), ("g(2, 5)", "10", None),
    ("Define h(t) = t/2", "h(t) = t/2", "set"), ("h(8)", "4", None), ("k[x_] := x^3", "k(x) = x^3", "set"), ("k(2)", "8", None),
    ("cost := 10", "10", "set"), ("cost * 2", "20", None),              # not cos(t)
    ("b := c + 1", "c + 1", "set"), ("c := 4", "4", "set"), ("b", "5", None),
    ("x := x + 1", "3", "set"), ("x", "3", None),
    ("m := [[1,2],[3,4]]", "[[1, 2], [3, 4]]", "set"), ("det m", "-2", None),
    ("r := int t^2 from 0 to 3", "9", "set"), ("s := solve 2w = 3", "3/2", "set"),
    ("L := 2.5", "5/2", "set"), ("L m to ft", "8.202099737 ft", None), ("round(L/3, 2)", "0.83", None),
    ("delvar x", "Deleted x", "del"), ("x + 1", "x + 1", None), ("Clear[a]", "Deleted a", "del"),
    ("clear all", "Deleted all", "clear"), ("y + 1", "y + 1", None),
]


def apply(defs, store):
    if not store:
        return defs
    if "set" in store:
        return [d for d in defs if d["name"] != store["set"]["name"]] + [store["set"]]
    if "del" in store:
        return [d for d in defs if d["name"] not in store["del"]]
    return [] if store.get("clear") else defs


def run_session():
    fails, defs = 0, []
    for q, want, change in SESSION:
        d = first(q, defs=json.dumps(defs))
        title = d["rows"][0]["t"] if d["rows"] else "<no rows>"
        got = next(iter(d.get("store", {})), None)
        ok = d["ok"] and (want is None or want in title) and got == change
        if not ok:
            fails += 1
            print("✗ %-36s -> %s  (store %s, expected %r / %s)" % (q, title, d.get("store"), want, change))
        elif VERBOSE:
            print("  %-36s -> %s" % (q, title))
        defs = apply(defs, d.get("store"))
    # the live preview reports the change too (the app applies it only after Enter) and says so
    d = first("q := 7", quick=True)
    if not (d["ok"] and d["store"]["set"]["name"] == "q" and "Enter" in d["rows"][0]["s"]):
        fails += 1
        print("✗ preview of a definition:", d)
    # a broken stored entry is skipped, the rest still works
    d = first("p + 1", defs=json.dumps([{"name": "bad", "params": [], "value": "(("}, {"name": "p", "value": "1"}]))
    if not (d["ok"] and d["rows"][0]["t"] == "2"):
        fails += 1
        print("✗ broken stored entry:", d)
    return fails, len(SESSION) + 2


# Currencies: the app sends its last download of the rates (CLP per unit) with every request.
RATES = json.dumps({"source": "findic.cl", "fetched": "2026-12-15T21:05:00Z", "rates": {
    "UF": {"v": 41550.02, "d": "2026-12-15"}, "USD": {"v": 1030.7, "d": "2026-12-15"},
    "EUR": {"v": 1107.33, "d": "2026-12-15"}, "UTM": {"v": 72802, "d": "2026-12-01"}}})
NNBSP = "\u202f"
CURRENCY = [   # (input, expected first-row title, expected copy value)
    ("3 uf to clp", "124 650.06 CLP", "124650.06"), ("1 uf", "41 550.02 CLP", "41550.02"),
    ("2 utm", "145 604 CLP", "145604"), ("5 usd in clp", "5 153.50 CLP", "5153.5"),
    ("50000 pesos en dólares", "48.51 USD", None), ("$1000000 to uf", "24.07 UF", None),
    ("US$ 20 to clp", "20 614 CLP", "20614"), ("3 uf + 200 usd to clp", "330 790.06 CLP", "330790.06"),
    ("10 uf to usd, eur", "403.12 USD", None), ("1000 to usd", "0.97 USD", None),
    ("20 euros a pesos", "22 146.60 CLP", "22146.6"), ("2*(3 uf - 1 utm) ▸ usd", "100.61 USD", None),
    ("100000 clp", "2.41 UF", None), ("1 Unidad de Fomento", "41 550.02 CLP", None),
    ("rates", "41 550.02 CLP", "41550.02"), ("1 mm to in", "0.03937007874 in", None), ("255 in hex", "0xff", None),
]
CURRENCY_BAD = ["x uf to clp", "abc to usd"]


def run_currency():
    fails = 0
    for q, want, copy in CURRENCY:
        d = json.loads(E.evaluate_json(q, "", False, "[]", RATES))
        r = d["rows"][0] if d["rows"] else {"t": "<no rows>", "c": ""}
        if not (d["ok"] and r["t"].replace(NNBSP, " ") == want) or (copy is not None and r["c"] != copy):
            fails += 1
            print("✗ %-32s -> %r / %r  (expected %r / %r)" % (q, r["t"], r["c"], want, copy))
        elif VERBOSE:
            print("  %-32s -> %s" % (q, r["t"]))
    for q in CURRENCY_BAD:
        if json.loads(E.evaluate_json(q, "", False, "[]", RATES))["ok"]:
            fails += 1
            print("✗ should have failed: %r" % q)
    # no rates downloaded yet: a clear message, not a symbolic product u*f
    d = json.loads(E.evaluate_json("3 uf to clp", "", False, "[]", "{}"))
    if d["ok"] or "internet" not in d["rows"][0]["s"]:
        fails += 1
        print("✗ currency without rates:", d)
    # a stored variable named like a currency wins
    d = json.loads(E.evaluate_json("3 uf", "", False, json.dumps([{"name": "uf", "params": [], "value": "2"}]), RATES))
    if not (d["ok"] and d["rows"][0]["t"] == "6"):
        fails += 1
        print("✗ stored variable uf:", d)
    return fails, len(CURRENCY) + len(CURRENCY_BAD) + 2


def main():
    fails = 0
    t_all = time.time()
    for q, want in CASES:
        t = time.time()
        d = first(q)
        ms = (time.time() - t) * 1000
        rows = d["rows"]
        title = rows[0]["t"] if rows else "<no rows>"
        ok = d["ok"] and rows and (want is None or want in title)
        if not ok:
            fails += 1
        if VERBOSE or not ok:
            print("%s %-48s (%5.0f ms)" % ("  " if ok else "✗ ", q, ms))
            for r in rows[:6]:
                print("       %-56s | %s" % (r["t"][:56], r["s"][:60]))
            if not ok:
                print("       expected title to contain: %r" % want)
    for q in BAD:
        d = first(q)
        if d["ok"]:
            fails += 1
            print("✗ should have failed: %r -> %s" % (q, d["rows"]))
    # ans substitution
    d = first("ans * 2", ans="21")
    if not (d["ok"] and d["rows"][0]["t"] == "42"):
        fails += 1
        print("✗ ans substitution:", d)
    # quick mode must not compute extras
    d = json.loads(E.evaluate_json("x^2 - 5x + 6", "", True))
    if any("Derivative" in r["s"] for r in d["rows"]):
        fails += 1
        print("✗ quick mode computed extras")
    d = json.loads(E.evaluate_json("x^2 - 5x + 6", "", False))
    if not any("Derivative" in r["s"] for r in d["rows"]):
        fails += 1
        print("✗ full mode missing extras")
    # every non-integer solution gets a decimal row, fractions included; integers do not
    approx_cases = [("(5.51 + x) 0.5 = 6", "x ≈ 6.49"), ("x + y = 1, x - y = 0.5", "x ≈ 0.75,  y ≈ 0.25"),
                    ("x^2 = -1/4", "x ≈ -0.5i,  x ≈ 0.5i"), ("2x + 2 = 0", None)]
    for q, want in approx_cases:
        rows = first(q)["rows"]
        got = rows[1]["t"] if len(rows) > 1 and rows[1]["s"] == "Decimal approximation" else None
        if got != want:
            fails += 1
            print("✗ decimal row of %r: %r (expected %r)" % (q, got, want))
    session_fails, session_cases = run_session()
    session_cases += len(approx_cases)
    fails += session_fails
    cur_fails, cur_cases = run_currency()
    fails += cur_fails
    session_cases += cur_cases
    print("\n%d cases, %d failures, %.1f s" % (len(CASES) + len(BAD) + 3 + session_cases, fails, time.time() - t_all))
    sys.exit(1 if fails else 0)


if __name__ == "__main__":
    main()
