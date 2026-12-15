package com.mattia.calculator.input

import com.mattia.calculator.model.UserVar

/**
 * Autocomplete behind the Tab key + fish-style ghost suggestions (and the item lists the library reuses).
 * Pure Kotlin (no Android types) so it is unit-tested on the JVM.
 */
data class Completion(
    /** Text shown on the chip. */
    val label: String,
    /** Text that replaces the word being typed. */
    val insert: String,
    /** How many chars from the end of [insert] the caret should land (e.g. 1 for "sqrt()"). */
    val caretBack: Int = 0,
    val kind: Kind = Kind.Function,
    val hint: String = "",
) {
    enum class Kind { Command, Function, Constant, Keyword, Wolfram, Latex }
}

/** Gray text shown after the caret; Tab accepts it. */
data class Ghost(
    val text: String,
    val caretBack: Int = 0,
    val fromHistory: Boolean,
    /** Characters before the caret that the ghost replaces (case fixes, e.g. "Sq" -> "sqrt"). */
    val replaceLen: Int = 0,
) {
    /** What is drawn after the caret. */
    val display: String get() = if (replaceLen > 0) text.substring(replaceLen.coerceAtMost(text.length)) else text
}

/** Result of applying a completion / ghost: new text and caret position. */
data class Edit(val text: String, val caret: Int)

object Completions {

    private fun cmd(w: String, insert: String = "$w ", hint: String = "") = Completion(w, insert, 0, Completion.Kind.Command, hint)
    private fun fn(w: String, hint: String = "") = Completion(w, "$w()", 1, Completion.Kind.Function, hint)
    private fun const(w: String, hint: String = "") = Completion(w, w, 0, Completion.Kind.Constant, hint)
    private fun kw(w: String) = Completion(w, "$w ", 0, Completion.Kind.Keyword)
    private fun wl(w: String) = Completion("$w[]", "$w[]", 1, Completion.Kind.Wolfram)

    val COMMANDS = listOf(
        cmd("solve", hint = "solve x^2 = 4"),
        cmd("int", hint = "int x^2 from 0 to 1"),
        cmd("integrate", hint = "integrate sin x"),
        cmd("sum", hint = "sum 1 to 100"),
        cmd("prod", hint = "prod 1 to 5"),
        cmd("d/dx", hint = "d/dx x^3"),
        cmd("derivative", "derivative of ", "derivative of sin x"),
        cmd("lim", "lim x->0 ", "lim x->0 sin(x)/x"),
        cmd("limit", "limit of ", "limit of 1/x as x->oo"),
        cmd("factor", hint = "factor x^2 - 1"),
        cmd("expand", hint = "expand (x+1)^3"),
        cmd("simplify"),
        cmd("taylor", "taylor series of ", "taylor series of cos x"),
        cmd("series"),
        cmd("roots", "roots of "),
        cmd("partial", "partial fractions "),
        cmd("det"),
        cmd("inverse", "inverse of "),
        cmd("eigenvalues", "eigenvalues of "),
        cmd("numeric"),
        cmd("hex"), cmd("bin"),
    )

    val FUNCTIONS = listOf(
        fn("sqrt", "√x"), fn("round", "round(x, n): n decimals"), fn("cbrt", "∛x"), fn("root", "root(x, n)"), fn("abs", "|x|"), fn("sin"), fn("cos"), fn("tan"), fn("cot"),
        fn("sec"), fn("csc"), fn("asin", "sin⁻¹"), fn("acos", "cos⁻¹"), fn("atan", "tan⁻¹"), fn("sinh"), fn("cosh"), fn("tanh"),
        fn("ln", "natural log"), fn("log", "log(x, b)"), fn("log2"), fn("log10"), fn("exp", "eˣ"), fn("floor", "⌊x⌋"), fn("ceil", "⌈x⌉"),
        fn("gcd"), fn("lcm"), fn("binomial", "n choose k"), fn("factorial", "n!"), fn("gamma", "Γ(x)"), fn("erf"), fn("zeta", "ζ(s)"),
        fn("max"), fn("min"), fn("mod", "a mod n"), fn("re", "real part"), fn("im", "imaginary part"), fn("arg"), fn("conjugate"), fn("isprime"),
        fn("prime", "n-th prime"), fn("fibonacci"), fn("totient", "φ(n)"),
    )

    val CONSTANTS = listOf(
        const("pi", "π"), const("e", "Euler's number"), const("oo", "∞"), const("infinity"),
        const("ans", "last answer"), const("phi", "golden ratio"), const("tau", "2π"), const("deg", "degree"),
    )

    val KEYWORDS = listOf(kw("from"), kw("to"), kw("for"), kw("wrt"), kw("where"), kw("as"), kw("of"), kw("step"), kw("order"), kw("around"))

    /** Currencies the engine converts with the downloaded rates (`3 uf to clp`). */
    val CURRENCIES = listOf(
        "uf" to "Unidad de Fomento", "clp" to "Chilean peso", "usd" to "dólar observado",
        "utm" to "Unidad Tributaria", "eur" to "euro", "rates" to "today's UF, USD, EUR, UTM",
    ).map { (w, hint) -> Completion(w, "$w ", 0, Completion.Kind.Keyword, hint) }

    val WOLFRAM = listOf(
        "Integrate", "Solve", "Sum", "Product", "D", "Limit", "Series", "N", "Factor", "Expand",
        "Simplify", "FullSimplify", "Apart", "FactorInteger", "PrimeQ", "Det", "Inverse", "Eigenvalues",
        "Sqrt", "Sin", "Cos", "Tan", "Log", "Exp", "Abs",
    ).map { wl(it) }

    /** Defining and deleting stored variables (shown in the library's Vars tab, completed by Tab). */
    val DEFINE = listOf(
        Completion(":=", " := ", 0, Completion.Kind.Keyword, "store: a := 2"),
        Completion("f(x) :=", "f(x) := ", 0, Completion.Kind.Command, "define a function"),
        cmd("delvar", hint = "delvar a, f  (delete)"),
        Completion("clear all", "clear all", 0, Completion.Kind.Command, "delete every definition"),
        Completion("|", " | ", 0, Completion.Kind.Keyword, "with: x^2 | x = 3"),
    )

    val ALL = COMMANDS + FUNCTIONS + CONSTANTS + KEYWORDS + CURRENCIES + WOLFRAM + DEFINE.filter { it.label == "delvar" }

    /** The user's own names, so Tab completes them too (`f` -> `f()`). */
    fun forVariables(vars: List<UserVar>): List<Completion> = vars.map { v ->
        if (v.isFunction) Completion(v.name, "${v.name}()", 1, Completion.Kind.Function, "${v.head} = ${v.shown}")
        else Completion(v.name, v.name, 0, Completion.Kind.Constant, "= ${v.shown}")
    }

    private fun tex(label: String, insert: String, caretBack: Int = 0, hint: String = "") =
        Completion(label, insert, caretBack, Completion.Kind.Latex, hint)

    /** LaTeX snippets for the library's LaTeX tab (the engine translates LaTeX, see SYNTAX.md). */
    val LATEX = listOf(
        tex("\\frac{a}{b}", "\\frac{}{}", 3, "fraction"),
        tex("\\sqrt{x}", "\\sqrt{}", 1, "square root"),
        tex("\\sqrt[n]{x}", "\\sqrt[]{}", 3, "n-th root"),
        tex("x^{n}", "^{}", 1, "power"),
        tex("x_{i}", "_{}", 1, "subscript"),
        tex("\\int f\\,dx", "\\int \\,dx", 4, "integral"),
        tex("\\int_a^b", "\\int_{}^{} \\,dx", 9, "definite integral"),
        tex("\\sum_{n=a}^{b}", "\\sum_{n=}^{}", 4, "sum"),
        tex("\\prod_{k=a}^{b}", "\\prod_{k=}^{}", 4, "product"),
        tex("\\lim_{x\\to a}", "\\lim_{x \\to }", 1, "limit"),
        tex("\\frac{d}{dx}", "\\frac{d}{dx} ", 0, "derivative"),
        tex("\\left( \\right)", "\\left(\\right)", 7, "big brackets"),
        tex("\\left| \\right|", "\\left|\\right|", 7, "absolute value"),
        tex("\\binom{n}{k}", "\\binom{}{}", 3, "binomial"),
        tex("\\log_{b}", "\\log_{}", 1, "log base b"),
        tex("\\cdot", "\\cdot ", 0, "×"),
        tex("\\times", "\\times ", 0, "×"),
        tex("\\div", "\\div ", 0, "÷"),
        tex("\\infty", "\\infty", 0, "∞"),
        tex("\\pi", "\\pi ", 0, "π"),
        tex("\\leq", "\\leq ", 0, "≤"),
        tex("\\geq", "\\geq ", 0, "≥"),
        tex("\\neq", "\\neq ", 0, "≠"),
        tex("\\to", "\\to ", 0, "→"),
        tex("\\sin", "\\sin ", 0, "sine"),
        tex("\\cos", "\\cos ", 0, "cosine"),
        tex("\\tan", "\\tan ", 0, "tangent"),
        tex("\\ln", "\\ln ", 0, "natural log"),
        tex("pmatrix", "\\begin{pmatrix}  \\end{pmatrix}", 14, "matrix:  &  between cells,  \\\\  between rows"),
        tex("vmatrix", "\\begin{vmatrix}  \\end{vmatrix}", 14, "determinant"),
    )

    private val GREEK_NAMES = ("alpha beta gamma delta epsilon zeta eta theta iota kappa lambda mu nu xi rho sigma tau " +
        "upsilon phi chi psi omega varepsilon vartheta varphi Gamma Delta Theta Lambda Xi Pi Sigma Upsilon Phi Psi Omega").split(' ')

    /**
     * Completions for a word typed right after a backslash: `\fr` + Tab -> `\frac{}{}`.
     * The backslash stays; only the command name is completed.
     */
    val LATEX_WORDS: List<Completion> = (
        LATEX.filter { it.insert.startsWith("\\") && !it.insert.startsWith("\\begin") }.map {
            val body = it.insert.drop(1)
            Completion(body.takeWhile(Char::isLetter), body, it.caretBack, Completion.Kind.Latex, it.hint)
        } + listOf(
            tex("dfrac", "dfrac{}{}", 3), tex("begin", "begin{pmatrix}  \\end{pmatrix}", 14, "matrix"),
            tex("partial", "partial "), tex("mathrm", "mathrm{}", 1), tex("text", "text{}", 1),
            tex("arcsin", "arcsin "), tex("arccos", "arccos "), tex("arctan", "arctan "), tex("exp", "exp "),
            tex("log", "log "), tex("lfloor", "lfloor  \\rfloor", 8), tex("lceil", "lceil  \\rceil", 7),
            tex("quad", "quad "), tex("le", "le "), tex("ge", "ge "),
        ) + GREEK_NAMES.map { tex(it, it) }
        ).distinctBy { it.label }

    /** Chips shown when the input is empty. */
    val STARTERS = listOf("solve", "int", "sum", "d/dx", "lim", "factor").map { w -> COMMANDS.first { it.label == w } } +
        listOf(FUNCTIONS.first { it.label == "sqrt" }, CONSTANTS.first { it.label == "pi" }, CONSTANTS.first { it.label == "ans" })

    private val WORD = Regex("[A-Za-z_][A-Za-z0-9_]*$")

    /** Start index and text of the identifier that ends at [caret] ("" when none). */
    fun wordAt(text: String, caret: Int): Pair<Int, String> {
        val before = text.substring(0, caret.coerceIn(0, text.length))
        val m = WORD.find(before) ?: return caret to ""
        // "2sin" -> the word is "sin"; "x2" stays "x2"
        return m.range.first to m.value
    }

    /** Context-aware keyword hints for when the caret follows a space. */
    private fun contextual(text: String): List<Completion> {
        val t = text.trimEnd().lowercase()
        if (t.isEmpty()) return emptyList()
        val out = mutableListOf<Completion>()
        val first = t.substringBefore(' ')
        val words = t.split(Regex("\\s+"))
        fun kw(w: String) = KEYWORDS.first { it.label == w }
        when (first) {
            "int", "integrate", "integral" -> {
                if ("from" !in words) { out += Completion("dx", "dx ", 0, Completion.Kind.Keyword); out += kw("from") }
                else if ("to" !in words) out += kw("to")
            }
            "sum", "prod", "product" -> {
                if ("from" !in words && "to" !in words) { out += kw("to"); out += kw("from") }
                else if ("to" !in words) out += kw("to")
                else if ("step" !in words) out += kw("step")
            }
            "solve" -> if ("for" !in words && '=' in t) out += kw("for")
            "lim", "limit" -> if ("as" !in words && first == "limit") out += kw("as")
            "derivative" -> if ("wrt" !in words) out += kw("wrt")
            "taylor", "series" -> if ("around" !in words) out += kw("around")
        }
        return out
    }

    /**
     * Completions for the word at the caret. Prefix matches first (commands first when the
     * word starts the line), then fuzzy subsequence matches ("sqr" -> sqrt, "itg" -> integrate).
     */
    fun suggest(text: String, caret: Int, limit: Int = 12, extra: List<Completion> = emptyList()): List<Completion> {
        val all = if (extra.isEmpty()) ALL else extra + ALL
        if (text.isBlank()) return STARTERS
        val (start, word) = wordAt(text, caret)
        if (start > 0 && text[start - 1] == '\\') {
            // LaTeX command name: only LaTeX completions make sense here
            if (word.isEmpty()) return emptyList()
            return LATEX_WORDS.filter { it.label.startsWith(word, ignoreCase = true) && !(it.label == word && it.insert.trim() == word) }
                .sortedWith(compareBy({ !it.label.startsWith(word) }, { it.label.length }))
                .take(limit)
        }
        if (word.isEmpty()) {
            val prev = text.getOrNull(caret - 1)
            return if (prev == ' ') contextual(text.substring(0, caret)) else emptyList()
        }
        val atLineStart = text.substring(0, start).isBlank()
        val prefix = all.filter { it.label.startsWith(word, ignoreCase = true) && !(it.label == word && it.insert.trim() == word) }
            .sortedWith(
                compareBy<Completion>(
                    { !it.label.startsWith(word) },                                   // exact-case first
                    { if (atLineStart) it.kind != Completion.Kind.Command else it.kind == Completion.Kind.Command },
                    { it.kind == Completion.Kind.Wolfram && !word[0].isUpperCase() },
                    { it.label.length },
                ),
            )
        val fuzzy = if (word.length < 2) emptyList() else
            Fuzzy.rank(word, all.filter { it !in prefix && it.label.first().equals(word.first(), true) }) { it.label }
                .filter { it.second.score >= word.length * 16 }
                .map { it.first }
        return (prefix + fuzzy).distinctBy { it.label }.take(limit)
    }

    /**
     * The gray suggestion after the caret:
     *  1. fish-style: the most recent history line that starts with the whole input;
     *  2. otherwise the best completion of the current word.
     * Only offered when the caret is at the end of the text.
     */
    fun ghost(text: String, caret: Int, historyNewestFirst: List<String>, suggestions: List<Completion>): Ghost? {
        if (text.isEmpty() || caret != text.length) return null
        historyNewestFirst.firstOrNull { it.length > text.length && it.startsWith(text) }?.let {
            return Ghost(it.substring(text.length), fromHistory = true)
        }
        val (_, word) = wordAt(text, caret)
        if (word.isEmpty()) return null
        val top = suggestions.firstOrNull { it.insert.startsWith(word, ignoreCase = true) && it.insert.length > word.length }
            ?: return null
        // Replace the typed word when its case differs ("Sq" -> "sqrt()")
        return if (top.insert.startsWith(word)) {
            Ghost(top.insert.substring(word.length), top.caretBack, fromHistory = false)
        } else {
            Ghost(top.insert, top.caretBack, fromHistory = false, replaceLen = word.length)
        }
    }

    fun applyGhost(text: String, ghost: Ghost): Edit {
        val base = text.substring(0, text.length - ghost.replaceLen)
        val newText = base + ghost.text
        return Edit(newText, newText.length - ghost.caretBack)
    }

    fun apply(text: String, caret: Int, c: Completion): Edit {
        val (start, word) = wordAt(text, caret)
        val from = if (word.isEmpty()) caret else start
        var insert = c.insert
        // keep one space between a previous token and a keyword/command
        if (c.kind == Completion.Kind.Keyword && from > 0 && text[from - 1] != ' ') insert = " $insert"
        val after = text.substring(caret)
        val newText = text.substring(0, from) + insert + after
        return Edit(newText, from + insert.length - c.caretBack)
    }
}
