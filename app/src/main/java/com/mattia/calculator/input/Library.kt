package com.mattia.calculator.input

/**
 * Contents of the library pop-up (the TI-Nspire-style catalog opened from the accessory bar).
 * Pure Kotlin (no Android types) so it is unit-tested on the JVM.
 *
 * Items are [Completion]s, but unlike a completion they are inserted AT THE CARET
 * (replacing the selection), not in place of the word being typed: picking α after `2x`
 * must give `2xα`, not `α`.
 */
data class LibrarySection(
    val title: String,
    val items: List<Completion>,
    /** Grid cells per item: 1 = symbol key, 2 = function, 3 = command with an example. */
    val span: Int = 1,
)

data class LibraryTab(val title: String, val sections: List<LibrarySection>)

object Library {

    private fun sym(label: String, insert: String = label, caretBack: Int = 0, hint: String = "") =
        Completion(label, insert, caretBack, Completion.Kind.Constant, hint)

    private val GREEK_LOWER = "α alpha,β beta,γ gamma,δ delta,ε epsilon,ζ zeta,η eta,θ theta,ι iota,κ kappa,λ lambda," +
        "μ mu,ν nu,ξ xi,π pi,ρ rho,σ sigma,τ tau,υ upsilon,φ phi,χ chi,ψ psi,ω omega"
    private val GREEK_UPPER = "Γ Gamma,Δ Delta,Θ Theta,Λ Lambda,Ξ Xi,Π Pi,Σ Sigma,Υ Upsilon,Φ Phi,Ψ Psi,Ω Omega"

    private fun greek(spec: String) = spec.split(',').map { e ->
        val (glyph, name) = e.split(' ')
        // π is the constant pi; every other Greek letter is a variable
        sym(glyph, hint = if (glyph == "π") "pi (constant)" else name)
    }

    val TABS: List<LibraryTab> = listOf(
        LibraryTab(
            "Calculus",
            listOf(
                LibrarySection("Commands", Completions.COMMANDS.filter { it.label !in setOf("integrate", "derivative", "limit", "series") }, span = 3),
                LibrarySection("Keywords", Completions.KEYWORDS, span = 2),
                LibrarySection("Wolfram Language", Completions.WOLFRAM.take(14), span = 2),
            ),
        ),
        LibraryTab(
            "Functions",
            listOf(LibrarySection("Functions", Completions.FUNCTIONS, span = 2)),
        ),
        LibraryTab(
            "Symbols",
            listOf(
                LibrarySection(
                    "Operators",
                    listOf(
                        sym("+"), sym("−", "-", hint = "minus"), sym("×", hint = "times"), sym("÷", hint = "divide"),
                        sym("^", hint = "power"), sym("√", hint = "root"), sym("( )", "()", 1), sym("[ ]", "[]", 1),
                        sym("| |", "||", 1, "absolute"), sym("!", hint = "factorial"), sym("%"), sym("°", hint = "degree"),
                        sym("²"), sym("³"), sym(","), sym("∫", hint = "integral"), sym("∑", hint = "sum"), sym("∏", hint = "product"),
                    ),
                ),
                LibrarySection(
                    "Relations",
                    listOf(sym("="), sym("≠"), sym("<"), sym(">"), sym("≤"), sym("≥"), sym("→", hint = "tends to")),
                ),
                LibrarySection(
                    "Constants",
                    listOf(
                        sym("π", hint = "pi"), sym("e", hint = "Euler"), sym("i", hint = "imaginary"), sym("∞", hint = "infinity"),
                        sym("φ", "phi", hint = "golden ratio"), sym("τ", "tau", hint = "2π"), sym("γ", "EulerGamma", hint = "Euler–Mascheroni"),
                        sym("ans", "ans", hint = "last answer"),
                    ),
                ),
            ),
        ),
        LibraryTab(
            "Letters",
            listOf(
                LibrarySection("Greek", greek(GREEK_LOWER)),
                LibrarySection("Greek capitals", greek(GREEK_UPPER)),
                LibrarySection("Latin", ('a'..'z').map { sym(it.toString()) } + ('A'..'Z').map { sym(it.toString()) }),
            ),
        ),
        LibraryTab("LaTeX", listOf(LibrarySection("LaTeX", Completions.LATEX, span = 3))),
    )

    /**
     * Inserts [item] at the caret, replacing the selection [selStart]..[selEnd].
     * Commands and keywords are words, so they get a space in front when glued to a previous token.
     */
    fun insert(text: String, selStart: Int, selEnd: Int, item: Completion): Edit {
        val a = minOf(selStart, selEnd).coerceIn(0, text.length)
        val b = maxOf(selStart, selEnd).coerceIn(0, text.length)
        val before = text.substring(0, a)
        var ins = item.insert
        val isWord = item.kind == Completion.Kind.Command || item.kind == Completion.Kind.Keyword
        if (isWord && before.isNotEmpty() && !before.last().isWhitespace()) ins = " $ins"
        val newText = before + ins + text.substring(b)
        return Edit(newText, before.length + ins.length - item.caretBack)
    }
}
