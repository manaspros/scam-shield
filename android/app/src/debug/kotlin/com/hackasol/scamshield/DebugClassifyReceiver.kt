package com.hackasol.scamshield

import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent
import android.util.Base64
import android.util.Log
import com.hackasol.scamshield.core.ClassifyRequest
import com.hackasol.scamshield.core.Source
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch
import org.json.JSONArray
import org.json.JSONObject

/**
 * DEBUG BUILDS ONLY (src/debug). Classifies text through the same TextApi the app uses and logs one JSON line per text
 * under the tag ScamShield/Eval, so scripts/device_eval.py can score a CSV on a real phone or emulator.
 *
 *   adb shell am broadcast -n com.hackasol.scamshield/.DebugClassifyReceiver \
 *       -a com.hackasol.scamshield.DEBUG_CLASSIFY --es id row7 --es b64 <base64 utf-8 text> [--es source PASTE]
 *
 * Text travels base64 so quotes, Devanagari and shell metacharacters survive `adb shell`.
 */
class DebugClassifyReceiver : BroadcastReceiver() {
    override fun onReceive(context: Context, intent: Intent) {
        val id = intent.getStringExtra("id") ?: "?"
        val text = intent.getStringExtra("b64")?.let { String(Base64.decode(it, Base64.DEFAULT), Charsets.UTF_8) }
            ?: intent.getStringExtra("text") ?: return
        val source = Source.parse(intent.getStringExtra("source") ?: "PASTE")
        val app = context.applicationContext
        // No goAsync: a slow emulator inference would outlive the broadcast timeout. Keep the app open while testing.
        SCOPE.launch {
            try {
                TextApi.init(app)
                // The model loads in the background on first use; wait for it (up to 3 min) unless asked not to.
                if (intent.getBooleanExtra("waitModel", true)) {
                    var waited = 0
                    while (GemmaClassifier.status == GemmaClassifier.Status.LOADING && waited < 180_000) { delay(500); waited += 500 }
                }
                val v = TextApi.classifyWithoutLog(ClassifyRequest(text, source = source))
                val out = JSONObject()
                    .put("id", id)
                    .put("label", v.label.name)
                    .put("confidence", v.confidence)
                    .put("scamType", v.scamType?.name ?: JSONObject.NULL)
                    .put("engine", v.engine)
                    .put("latencyMs", v.latencyMs)
                    .put("reason", v.reason)
                    .put("triggers", JSONArray(v.triggers))
                    .put("model", GemmaClassifier.modelPath?.substringAfterLast('/') ?: JSONObject.NULL)
                    .put("modelStatus", GemmaClassifier.status.name)
                Log.i(TAG, out.toString())
            } catch (t: Throwable) {
                Log.e(TAG, JSONObject().put("id", id).put("error", t.toString()).toString())
            }
        }
    }

    companion object {
        private const val TAG = "ScamShield/Eval"
        private val SCOPE = CoroutineScope(SupervisorJob() + Dispatchers.Default)
    }
}
