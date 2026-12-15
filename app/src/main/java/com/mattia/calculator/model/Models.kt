package com.mattia.calculator.model

import kotlinx.serialization.SerialName
import kotlinx.serialization.Serializable

/** One answer line produced by the engine: title, subtitle (what was computed), copy value. */
@Serializable
data class ResultRow(
    @SerialName("t") val title: String,
    @SerialName("s") val subtitle: String = "",
    @SerialName("c") val copy: String = title,
)

/** What `calc_engine.evaluate_json` returns. */
@Serializable
data class EngineReply(
    val ok: Boolean,
    val rows: List<ResultRow> = emptyList(),
    val ms: Long = 0,
    /** Set when the input was `name := value` or `delvar name`; applied only after Enter. */
    val store: StoreChange? = null,
)

/**
 * A stored definition (TI-Nspire `a := 2`, `f(x) := x^2 + 1`), kept until deleted.
 * [value] is the engine's own SymPy text (sstr), [shown] the pretty form for the UI.
 */
@Serializable
data class UserVar(
    val name: String,
    val params: List<String> = emptyList(),
    val value: String,
    val shown: String = value,
) {
    val isFunction: Boolean get() = params.isNotEmpty()
    /** `a` or `f(x, y)`. */
    val head: String get() = if (isFunction) "$name(${params.joinToString(", ")})" else name
}

/** Change to the stored definitions requested by the engine. */
@Serializable
data class StoreChange(
    val set: UserVar? = null,
    val del: List<String> = emptyList(),
    val clear: Boolean = false,
) {
    /** The definitions after this change; a redefined name keeps its place in the list. */
    fun applyTo(vars: List<UserVar>): List<UserVar> = when {
        clear -> emptyList()
        set != null -> if (vars.any { it.name == set.name }) vars.map { if (it.name == set.name) set else it } else vars + set
        else -> vars.filter { it.name !in del }
    }
}

/** Document of files/variables.json. */
@Serializable
data class VariablesFile(
    val app: String = "Calculator",
    val format: Int = 1,
    val vars: List<UserVar> = emptyList(),
)

/** One line of history, persisted in files/history.json and in exported JSON files. */
@Serializable
data class HistoryEntry(
    val id: String,
    val input: String,
    val rows: List<ResultRow>,
    val ok: Boolean = true,
    /** Unix epoch milliseconds. */
    val timestamp: Long,
    /** Engine compute time in ms. */
    val ms: Long = 0,
) {
    val answer: String get() = rows.firstOrNull()?.title.orEmpty()
}

/** Top-level document of history.json and of exports (format is documented in docs/HISTORY_FORMAT.md). */
@Serializable
data class HistoryFile(
    val app: String = "Calculator",
    val format: Int = 1,
    val exportedAt: String? = null,
    val entries: List<HistoryEntry> = emptyList(),
)

sealed interface EngineResult {
    data class Done(val reply: EngineReply) : EngineResult
    data object Timeout : EngineResult
    data class Failed(val message: String) : EngineResult
}
