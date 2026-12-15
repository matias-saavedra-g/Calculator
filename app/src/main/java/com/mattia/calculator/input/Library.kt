package com.mattia.calculator.input

import com.mattia.calculator.model.UserVar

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
    /** Items are the user's definitions: each gets a delete button. */
    val deletable: Boolean = false,
    /** Shown instead of the items when there are none. */
    val empty: String = "",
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

    private fun unit(label: String, hint: String) = Completion(label, label, 0, Completion.Kind.Keyword, hint)

    /** Common units (the engine knows many more, with every SI prefix: see SYNTAX.md). */
    val UNITS: List<LibrarySection> = listOf(
        LibrarySection("Convert", listOf(Completion("to", "to ", 0, Completion.Kind.Keyword, "1 mm to in"), Completion("per", "per ", 0, Completion.Kind.Keyword, "km per h")), span = 2),
        LibrarySection(
            "Currency (downloaded daily)",
            listOf(
                unit("CLP", "Chilean peso"), unit("UF", "Unidad de Fomento"), unit("USD", "dólar observado"),
                unit("UTM", "Unidad Tributaria"), unit("EUR", "euro"),
                Completion("rates", "rates", 0, Completion.Kind.Keyword, "today's values"),
            ),
            span = 2,
        ),
        LibrarySection("Length", listOf(unit("mm", "millimetre"), unit("cm", "centimetre"), unit("m", "metre"), unit("km", "kilometre"), unit("in", "inch"), unit("ft", "foot"), unit("yd", "yard"), unit("mi", "mile"), unit("nmi", "nautical mile"), unit("µm", "micrometre")), span = 2),
        LibrarySection("Mass", listOf(unit("mg", "milligram"), unit("g", "gram"), unit("kg", "kilogram"), unit("t", "tonne"), unit("oz", "ounce"), unit("lb", "pound")), span = 2),
        LibrarySection("Temperature", listOf(unit("°C", "Celsius"), unit("°F", "Fahrenheit"), unit("K", "kelvin"), unit("°R", "Rankine")), span = 2),
        LibrarySection("Energy", listOf(unit("J", "joule"), unit("kJ", "kilojoule"), unit("MJ", "megajoule"), unit("cal", "calorie"), unit("kcal", "kilocalorie"), unit("Wh", "watt-hour"), unit("kWh", "kilowatt-hour"), unit("BTU", "British thermal unit"), unit("eV", "electronvolt")), span = 2),
        LibrarySection("Power", listOf(unit("W", "watt"), unit("kW", "kilowatt"), unit("MW", "megawatt"), unit("hp", "horsepower")), span = 2),
        LibrarySection("Pressure", listOf(unit("Pa", "pascal"), unit("kPa", "kilopascal"), unit("MPa", "megapascal"), unit("bar", "bar"), unit("atm", "atmosphere"), unit("psi", "pound/in²"), unit("mmHg", "mm of mercury")), span = 2),
        LibrarySection("Speed", listOf(unit("m/s", "metre/second"), unit("km/h", "kilometre/hour"), unit("mph", "mile/hour"), unit("kn", "knot")), span = 2),
        LibrarySection("Volume and area", listOf(unit("mL", "millilitre"), unit("L", "litre"), unit("m³", "cubic metre"), unit("gal", "US gallon"), unit("m²", "square metre"), unit("ha", "hectare"), unit("acre", "acre")), span = 2),
        LibrarySection("Time", listOf(unit("s", "second"), unit("min", "minute"), unit("h", "hour"), unit("day", "day"), unit("week", "week"), unit("year", "year")), span = 2),
        LibrarySection("Force, angle, data", listOf(unit("N", "newton"), unit("kN", "kilonewton"), unit("lbf", "pound-force"), unit("deg", "degree"), unit("rad", "radian"), unit("B", "byte"), unit("kB", "kilobyte"), unit("MB", "megabyte"), unit("GiB", "gibibyte")), span = 2),
    )

    /** The Vars tab: the user's definitions (tap = insert, ✕ = delete) and how to make more. */
    fun varsTab(vars: List<UserVar>): LibraryTab = LibraryTab(
        "Vars",
        listOf(
            LibrarySection(
                "Stored",
                Completions.forVariables(vars).zip(vars) { c, v -> c.copy(label = v.head, hint = "= ${v.shown}") },
                span = 3,
                deletable = true,
                empty = "Nothing stored yet. Type  a := 2  or  f(x) := x^2 + 1  and press Enter.",
            ),
            LibrarySection("Define", Completions.DEFINE, span = 2),
        ),
    )

    fun tabs(vars: List<UserVar>): List<LibraryTab> = TABS.take(2) + varsTab(vars) + LibraryTab("Units", UNITS) + TABS.drop(2)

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
