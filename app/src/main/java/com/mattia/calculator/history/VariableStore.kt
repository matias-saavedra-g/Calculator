package com.mattia.calculator.history

import android.content.Context
import android.util.AtomicFile
import com.mattia.calculator.model.UserVar
import com.mattia.calculator.model.VariablesFile
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import kotlinx.serialization.builtins.ListSerializer
import kotlinx.serialization.json.Json
import java.io.File

/**
 * Persists the stored definitions (`a := 2`, `f(x) := x^2 + 1`) in
 *   /data/data/<package>/files/variables.json
 * with the same atomic-write approach as [HistoryStore]. The engine process is stateless
 * (it is killed on timeouts), so the definitions live here and are sent with every request.
 */
class VariableStore(context: Context) {

    private val file = AtomicFile(File(context.filesDir, FILE_NAME))

    suspend fun load(): List<UserVar> = withContext(Dispatchers.IO) {
        try {
            if (!file.baseFile.exists()) emptyList()
            else JSON.decodeFromString(VariablesFile.serializer(), file.readFully().decodeToString()).vars
        } catch (e: Exception) {
            runCatching { file.baseFile.copyTo(File(file.baseFile.parentFile, "$FILE_NAME.corrupt"), overwrite = true) }
            emptyList()
        }
    }

    suspend fun save(vars: List<UserVar>) = withContext(Dispatchers.IO) {
        val bytes = JSON.encodeToString(VariablesFile.serializer(), VariablesFile(vars = vars)).encodeToByteArray()
        val out = file.startWrite()
        try {
            out.write(bytes)
            file.finishWrite(out)
        } catch (e: Exception) {
            file.failWrite(out)
            throw e
        }
    }

    companion object {
        const val FILE_NAME = "variables.json"

        private val JSON = Json {
            prettyPrint = true
            ignoreUnknownKeys = true
            encodeDefaults = true
        }
        private val COMPACT = Json { encodeDefaults = true }

        /** The `defs` argument of `calc_engine.evaluate_json`. */
        fun toEngineJson(vars: List<UserVar>): String = COMPACT.encodeToString(ListSerializer(UserVar.serializer()), vars)
    }
}
