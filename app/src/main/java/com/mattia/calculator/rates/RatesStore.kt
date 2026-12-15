package com.mattia.calculator.rates

import android.content.Context
import android.util.AtomicFile
import android.util.Log
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import kotlinx.serialization.Serializable
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonElement
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.doubleOrNull
import kotlinx.serialization.json.jsonObject
import kotlinx.serialization.json.jsonPrimitive
import java.io.File
import java.net.HttpURLConnection
import java.net.URL
import java.time.Instant
import java.time.temporal.ChronoUnit

/** One value: CLP per unit, and the date (yyyy-MM-dd) it is valid for. */
@Serializable
data class Rate(val v: Double, val d: String = "")

/** rates.json, and also the `rates` argument of `calc_engine.evaluate_json`. */
@Serializable
data class RatesFile(
    val source: String = "",
    /** ISO-8601 UTC time of the download. */
    val fetched: String = "",
    /** "UF", "USD", "EUR", "UTM" → CLP per unit. */
    val rates: Map<String, Rate> = emptyMap(),
) {
    fun ageHours(now: Instant = Instant.now()): Long =
        runCatching { ChronoUnit.HOURS.between(Instant.parse(fetched), now) }.getOrDefault(Long.MAX_VALUE)
}

/**
 * Downloads today's UF, dólar observado, euro and UTM (all in CLP) and keeps the last good
 * download in /data/data/<package>/files/rates.json, so conversions keep working offline.
 *
 * Sources, tried in order (see docs/DECISIONS.md §17 for why these three):
 *  1. findic.cl:     no key, no published limits, data from the Banco Central de Chile.
 *  2. api.boostr.cl: no key for the economy endpoints, 5 requests / 10 s per IP.
 *  3. mindicador.cl: the long-standing community API; kept last because it is often down.
 * Only a plain GET with a generic User-Agent leaves the phone: never what you type.
 */
class RatesStore(context: Context) {

    private val file = AtomicFile(File(context.filesDir, FILE_NAME))

    suspend fun load(): RatesFile? = withContext(Dispatchers.IO) {
        runCatching {
            if (file.baseFile.exists()) JSON.decodeFromString(RatesFile.serializer(), file.readFully().decodeToString()) else null
        }.getOrNull()?.takeIf { it.rates.isNotEmpty() }
    }

    private fun save(r: RatesFile) {
        val out = file.startWrite()
        try {
            out.write(JSON.encodeToString(RatesFile.serializer(), r).encodeToByteArray())
            file.finishWrite(out)
        } catch (e: Exception) {
            file.failWrite(out)
            throw e
        }
    }

    /** Tries each source in turn; returns (and saves) the first sane answer, or null if all fail. */
    suspend fun download(): RatesFile? = withContext(Dispatchers.IO) {
        for (src in SOURCES) {
            val rates = runCatching { sane(src.parse(JSON.parseToJsonElement(get(src.url)))) }
                .onFailure { Log.i(TAG, "${src.name}: ${it.message}") }
                .getOrNull() ?: continue
            val r = RatesFile(src.name, Instant.now().truncatedTo(ChronoUnit.SECONDS).toString(), rates)
            runCatching { save(r) }.onFailure { Log.w(TAG, "could not save rates", it) }
            return@withContext r
        }
        null
    }

    private fun get(url: String): String {
        val c = URL(url).openConnection() as HttpURLConnection
        try {
            c.connectTimeout = TIMEOUT_MS
            c.readTimeout = TIMEOUT_MS
            c.setRequestProperty("Accept", "application/json")
            c.setRequestProperty("User-Agent", "Calculator-Android")
            val code = c.responseCode
            if (code != 200) error("HTTP $code")
            return c.inputStream.use { it.readBytes().decodeToString() }
        } finally {
            c.disconnect()
        }
    }

    private class Source(val name: String, val url: String, val parse: (JsonElement) -> Map<String, Rate>)

    companion object {
        const val FILE_NAME = "rates.json"
        /** Rates change once a day; look again when the app comes back after this long. */
        const val REFRESH_AFTER_HOURS = 3L
        private const val TIMEOUT_MS = 6_000
        private const val TAG = "RatesStore"

        private val JSON = Json { ignoreUnknownKeys = true; encodeDefaults = true }
        private val COMPACT = Json { encodeDefaults = true }

        /** The `rates` argument of `calc_engine.evaluate_json`. */
        fun toEngineJson(r: RatesFile?): String = if (r == null) "{}" else COMPACT.encodeToString(RatesFile.serializer(), r)

        /** Our code → the source's key. */
        private val KEYS = listOf("UF" to "uf", "USD" to "dolar", "EUR" to "euro", "UTM" to "utm")

        private fun JsonElement.obj(key: String): JsonObject? = (this as? JsonObject)?.get(key) as? JsonObject
        private fun JsonObject.num(key: String): Double? = get(key)?.jsonPrimitive?.doubleOrNull
        private fun JsonObject.str(key: String): String = get(key)?.jsonPrimitive?.content.orEmpty().take(10)

        /** findic.cl and mindicador.cl share a shape: {"uf": {"valor": 41550.02, "fecha": "2026-12-15…"}, …} */
        private fun valorFecha(root: JsonElement) = KEYS.mapNotNull { (code, key) ->
            root.obj(key)?.let { o -> o.num("valor")?.let { code to Rate(it, o.str("fecha")) } }
        }.toMap()

        private val SOURCES = listOf(
            Source("findic.cl", "https://findic.cl/api/", ::valorFecha),
            Source("boostr.cl", "https://api.boostr.cl/economy/indicators.json") { root ->
                val data = root.jsonObject["data"] ?: error("no data")
                KEYS.mapNotNull { (code, key) ->
                    data.obj(key)?.let { o -> o.num("value")?.let { code to Rate(it, o.str("date")) } }
                }.toMap()
            },
            Source("mindicador.cl", "https://mindicador.cl/api", ::valorFecha),
        )

        /** Plausible ranges in CLP: a value outside them is a broken source, not a rate. */
        private val RANGE = mapOf(
            "UF" to 20_000.0..200_000.0, "USD" to 300.0..5_000.0,
            "EUR" to 300.0..6_000.0, "UTM" to 30_000.0..300_000.0,
        )

        /** Drops implausible values; a download without UF and USD is rejected (null). */
        internal fun sane(rates: Map<String, Rate>): Map<String, Rate>? =
            rates.filter { (k, r) -> RANGE[k]?.contains(r.v) == true }
                .takeIf { "UF" in it && "USD" in it }
    }
}
