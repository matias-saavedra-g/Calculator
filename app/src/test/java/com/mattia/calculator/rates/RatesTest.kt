package com.mattia.calculator.rates

import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Test

class RatesTest {
    private val good = mapOf(
        "UF" to Rate(41550.02, "2026-12-15"), "USD" to Rate(1030.7, "2026-12-15"),
        "EUR" to Rate(1107.33, "2026-12-15"), "UTM" to Rate(72802.0, "2026-12-01"),
    )

    @Test fun keepsPlausibleValues() = assertEquals(good, RatesStore.sane(good))

    @Test fun dropsImplausibleOptionalValue() =
        assertEquals(good - "UTM", RatesStore.sane(good + ("UTM" to Rate(0.0))))

    @Test fun rejectsDownloadWithoutUfOrUsd() {
        assertNull(RatesStore.sane(good - "UF"))
        assertNull(RatesStore.sane(good + ("USD" to Rate(1.0307))))    // a "USD" in thousands of pesos
    }

    @Test fun engineJson() {
        assertEquals("{}", RatesStore.toEngineJson(null))
        val js = RatesStore.toEngineJson(RatesFile("findic.cl", "2026-12-15T21:05:00Z", mapOf("UF" to Rate(41550.02, "2026-12-15"))))
        assertEquals("""{"source":"findic.cl","fetched":"2026-12-15T21:05:00Z","rates":{"UF":{"v":41550.02,"d":"2026-12-15"}}}""", js)
    }
}
