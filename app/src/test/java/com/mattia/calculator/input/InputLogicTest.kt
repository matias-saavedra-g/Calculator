package com.mattia.calculator.input

import org.junit.Assert.assertEquals
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

class FuzzyTest {
    @Test fun subsequenceMatches() {
        val m = Fuzzy.match("intx2", "int x^2 from 0 to 1")
        assertNotNull(m)
        assertEquals(listOf(0, 1, 2, 4, 6), m!!.positions)
    }

    @Test fun noMatch() = assertNull(Fuzzy.match("zzz", "int x^2"))

    @Test fun multipleTermsAreAnded() {
        assertNotNull(Fuzzy.match("sum 100", "sum 1 to 100"))
        assertNull(Fuzzy.match("sum 999", "sum 1 to 100"))
    }

    @Test fun consecutiveAndPrefixRankHigher() {
        val ranked = Fuzzy.rank("int", listOf("sin(t)", "x int", "int x^2")) { it }.map { it.first }
        assertEquals("int x^2", ranked.first())
        assertEquals("sin(t)", ranked.last())
    }

    @Test fun emptyQueryKeepsOrder() {
        val ranked = Fuzzy.rank("", listOf("b", "a")) { it }.map { it.first }
        assertEquals(listOf("b", "a"), ranked)
    }
}

class CompletionsTest {
    @Test fun startersWhenEmpty() = assertEquals(Completions.STARTERS, Completions.suggest("", 0))

    @Test fun prefixCompletesCommandAtLineStart() {
        val s = Completions.suggest("in", 2)
        assertEquals("int", s.first().label)
    }

    @Test fun functionCompletionPutsCaretInsideParens() {
        val c = Completions.FUNCTIONS.first { it.label == "sqrt" }
        val e = Completions.apply("2 + sq", 6, c)
        assertEquals("2 + sqrt()", e.text)
        assertEquals(9, e.caret)
    }

    @Test fun wordAfterDigitIsCompleted() {
        assertEquals(1 to "si", Completions.wordAt("2si", 3))
    }

    @Test fun contextualKeywords() {
        val labels = Completions.suggest("int x^2 ", 8).map { it.label }
        assertTrue("from" in labels)
        val sum = Completions.suggest("sum 1 ", 6).map { it.label }
        assertTrue("to" in sum)
    }

    @Test fun ghostPrefersHistory() {
        val g = Completions.ghost("int", 3, listOf("int x^2 from 0 to 1"), Completions.suggest("int", 3))
        assertEquals(" x^2 from 0 to 1", g!!.text)
        assertTrue(g.fromHistory)
    }

    @Test fun ghostFallsBackToCompletion() {
        val g = Completions.ghost("sq", 2, emptyList(), Completions.suggest("sq", 2))
        assertEquals("rt()", g!!.text)
        val e = Completions.applyGhost("sq", g)
        assertEquals("sqrt()", e.text)
        assertEquals(5, e.caret)
    }

    @Test fun capitalisedWordPrefersWolfram() {
        val g = Completions.ghost("Sq", 2, emptyList(), Completions.suggest("Sq", 2))!!
        assertEquals("rt[]", g.display)
        assertEquals("Sqrt[]", Completions.applyGhost("Sq", g).text)
    }

    @Test fun ghostFixesCase() {
        val g = Completions.ghost("SO", 2, emptyList(), Completions.suggest("SO", 2))!!
        assertEquals("lve ", g.display)
        assertEquals("solve ", Completions.applyGhost("SO", g).text)
    }

    @Test fun noGhostWhenCaretNotAtEnd() = assertNull(Completions.ghost("int x", 2, listOf("int x^2"), emptyList()))

    @Test fun keywordGetsLeadingSpace() {
        val from = Completions.KEYWORDS.first { it.label == "from" }
        assertEquals("int x^2 from ", Completions.apply("int x^2", 7, from).text)
    }
}

class LatexCompletionTest {
    @Test fun backslashWordCompletesLatexCommand() {
        val s = Completions.suggest("\\fr", 3)
        assertEquals("frac", s.first().label)
        val g = Completions.ghost("\\fr", 3, emptyList(), s)!!
        val e = Completions.applyGhost("\\fr", g)
        assertEquals("\\frac{}{}", e.text)
        assertEquals(6, e.caret)                      // inside the first {}
    }

    @Test fun backslashGreekName() {
        val e = Completions.apply("2\\alp", 5, Completions.suggest("2\\alp", 5).first())
        assertEquals("2\\alpha", e.text)
    }

    @Test fun noMathWordsAfterBackslash() =
        assertTrue(Completions.suggest("\\si", 3).all { it.kind == Completion.Kind.Latex })

    @Test fun bareBackslashSuggestsNothing() = assertTrue(Completions.suggest("x \\", 3).isEmpty())
}

class LibraryTest {
    private fun item(label: String) = Library.TABS.flatMap { t -> t.sections.flatMap { it.items } }.first { it.label == label }

    @Test fun symbolIsInsertedAtCaretNotReplacingTheWord() {
        val e = Library.insert("2x", 2, 2, item("α"))
        assertEquals("2xα", e.text)
        assertEquals(3, e.caret)
    }

    @Test fun insertsInTheMiddleAndReplacesSelection() {
        val e = Library.insert("a + b", 4, 5, item("π"))
        assertEquals("a + π", e.text)
        assertEquals(5, e.caret)
    }

    @Test fun functionPutsCaretInsideParens() {
        val e = Library.insert("2 + ", 4, 4, Completions.FUNCTIONS.first { it.label == "sqrt" })
        assertEquals("2 + sqrt()", e.text)
        assertEquals(9, e.caret)
    }

    @Test fun commandGetsSpaceWhenGluedToText() {
        val from = Completions.KEYWORDS.first { it.label == "from" }
        assertEquals("int x^2 from ", Library.insert("int x^2", 7, 7, from).text)
        assertEquals("int x^2 from ", Library.insert("int x^2 ", 8, 8, from).text)
    }

    @Test fun latexTemplateCaret() {
        val e = Library.insert("", 0, 0, Completions.LATEX.first { it.hint == "definite integral" })
        assertEquals("\\int_{}^{} \\,dx", e.text)
        assertEquals("\\int_{", e.text.substring(0, e.caret))
        val m = Library.insert("", 0, 0, Completions.LATEX.first { it.label == "pmatrix" })
        assertEquals("\\begin{pmatrix} ", m.text.substring(0, m.caret))
    }

    @Test fun every_tab_has_items_and_unique_keys() {
        for (t in Library.TABS) {
            assertTrue(t.title, t.sections.all { it.items.isNotEmpty() })
            for (s in t.sections) assertEquals(s.title, s.items.size, s.items.map { it.label }.toSet().size)
        }
    }
}
