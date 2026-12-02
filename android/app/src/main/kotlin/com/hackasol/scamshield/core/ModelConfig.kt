package com.hackasol.scamshield.core

/** Single source of truth for the on-device model download. Pure: no Android deps. */
object ModelConfig {
    const val URL = "https://github.com/AB527/open-model/releases/download/v1/gemma3-1b-it-int4.task"
    const val FILENAME = "gemma3-1b-it-int4.task"
    // Third-party mirror of Google's file: no checksum pinned. Pinned models (ModelSpec.sha256) are verified in ModelDownloader.finish.
    val SHA256: String? = null
}

/**
 * One downloadable on-device model. [url] null = not hosted yet ("coming soon" in the picker).
 * [minRamMb] is the total device RAM below which the model is too heavy to run comfortably.
 */
data class ModelSpec(
    val id: String,
    val name: String,
    val file: String,
    val url: String?,
    val sizeMb: Int,
    val minRamMb: Int,
    val tier: String, // "fast" | "balanced" | "best"
    /** Lower-case hex SHA-256 of the file; null = not pinned (size check only). */
    val sha256: String? = null,
) {
    fun toMap(): Map<String, Any?> = mapOf(
        "id" to id, "name" to name, "file" to file, "url" to url,
        "sizeMb" to sizeMb, "minRamMb" to minRamMb, "tier" to tier, "available" to (url != null), "sha256" to sha256,
    )
}

/** The models the picker offers, smallest first. Pure: no Android deps. */
object ModelCatalog {
    const val DEFAULT_ID = "gemma3-1b-int4"

    const val URL_270M = "https://github.com/AB527/open-model/releases/download/v1/gemma3-270m-it-q8.task"

    /** ScamShield's own model, release ScamShieldLLM-v1. For now the Gemma 3 1B file under its own name; the
     *  fine-tuned file replaces it later under a new release, with no app change beyond this entry. */
    const val SCAMSHIELD_LLM_ID = "scamshield-llm-v1"
    const val URL_SCAMSHIELD_LLM = "https://github.com/AB527/open-model/releases/download/ScamShieldLLM-v1/scamshield-llm-v1.task"

    /**
     * ScamShield's fine-tuned model (LoRA on Gemma 3 1B, ml/scamshield_ml/finetune.py, 2 epochs, int4 block32, KV 2048).
     * Listed after the base 1B so recommend() picks it on every phone that can run a 1B model. Needs MediaPipe
     * tasks-genai >= 0.10.35: files from litert-torch 0.10 give garbage on 0.10.24.
     */
    const val FINE_TUNED_ID = "scamshield-gemma3-1b-ft-v2"
    const val FINE_TUNED_FILE = "scamshield-gemma3-1b-ft-v2.task"
    const val URL_FINE_TUNED = "https://github.com/manaspros/scam-shield/releases/download/model-v2/$FINE_TUNED_FILE"
    const val SHA256_FINE_TUNED = "b24b35165a9747441df9d183afec4239b7b0a752de22baf8fd59184598e82037"

    // TODO(host): 3n-E2B (3.1 GB) is over GitHub's 2 GB asset limit; host it elsewhere and fill in its URL.
    val all: List<ModelSpec> = listOf(
        ModelSpec("gemma3-270m", "Gemma 3 · 270M", "gemma3-270m-it-q8.task", URL_270M, 304, 3_000, "fast"),
        // Before the 1B on purpose: recommend() takes the last model that fits, so the default stays Gemma 3 1B.
        ModelSpec(SCAMSHIELD_LLM_ID, "ScamShield LLM · v1", "scamshield-llm-v1.task", URL_SCAMSHIELD_LLM, 528, 4_000, "balanced"),
        ModelSpec(DEFAULT_ID, "Gemma 3 · 1B", ModelConfig.FILENAME, ModelConfig.URL, 555, 4_000, "balanced"),
        ModelSpec(FINE_TUNED_ID, "ScamShield LLM · v2", FINE_TUNED_FILE, URL_FINE_TUNED, 552, 4_000, "best", SHA256_FINE_TUNED),
        ModelSpec("gemma3n-e2b", "Gemma 3n · E2B", "gemma-3n-E2B-it-int4.task", null, 3_100, 8_000, "best"),
    )

    fun byId(id: String?): ModelSpec? = all.firstOrNull { it.id == id }

    fun byFile(file: String?): ModelSpec? = all.firstOrNull { it.file == file }

    /**
     * Our LoRA fine-tuned files carry "-ft" in the file name (e.g. scamshield-gemma3-1b-ft-v2.task), whether they come
     * from this list, the online models.json or a side-loaded file. Only those are trusted with the short prompt and
     * full say over the label; every other file is a base model, prompted few-shot and checked by [Fusion]'s guard.
     */
    fun isFineTuned(file: String?): Boolean = file != null && Regex("(?i)(^|[-_.])ft([-_.]|$)").containsMatchIn(file)

    fun promptStyle(file: String?): PromptStyle = if (isFineTuned(file)) PromptStyle.SHORT else PromptStyle.FEWSHOT

    /** Space to keep free beyond the file itself (DownloadManager temp + app data). */
    const val HEADROOM_MB = 150

    fun fits(spec: ModelSpec, totalRamMb: Long, freeStorageMb: Long): Boolean =
        totalRamMb >= spec.minRamMb && freeStorageMb >= spec.sizeMb + HEADROOM_MB

    /**
     * Largest hosted model that fits this phone's RAM and free storage; the smallest hosted one when none fits
     * (an unknown RAM of 0 counts as "fits anything", so a failed probe never hides the default).
     */
    fun recommend(totalRamMb: Long, freeStorageMb: Long): ModelSpec {
        val hosted = all.filter { it.url != null }
        val ram = if (totalRamMb <= 0) Long.MAX_VALUE else totalRamMb
        val free = if (freeStorageMb <= 0) Long.MAX_VALUE else freeStorageMb
        return hosted.lastOrNull { fits(it, ram, free) } ?: hosted.first()
    }
}

/** One offline speech (Vosk) model the user can pick in Settings › Speech model. */
data class SttSpec(val id: String, val name: String, val url: String, val zipName: String, val zipBytes: Long, val minRamMb: Long)

/** Offline STT (Vosk) model downloads. Pure: no Android deps. */
object SttModelConfig {
    val all = listOf(
        SttSpec("vosk-small-hi", "Hindi · Small", "https://alphacephei.com/vosk/models/vosk-model-small-hi-0.22.zip",
            "vosk-model-small-hi-0.22.zip", 44_458_845L, 0),
        SttSpec("vosk-small-en-in", "Indian English · Small", "https://alphacephei.com/vosk/models/vosk-model-small-en-in-0.4.zip",
            "vosk-model-small-en-in-0.4.zip", 36_000_000L, 0),
        SttSpec("vosk-hi", "Hindi · Large", "https://alphacephei.com/vosk/models/vosk-model-hi-0.22.zip",
            "vosk-model-hi-0.22.zip", 1_500_000_000L, 8000),
    )
    val default = all.first()
    fun byId(id: String?): SttSpec = all.firstOrNull { it.id == id } ?: default

    // Kept for older callers: the default model.
    val URL = default.url
    val ZIP_NAME = default.zipName
    val ZIP_BYTES = default.zipBytes
    /** Directory under filesDir the active model is extracted into (one model installed at a time). */
    const val DIR_NAME = "vosk-hi"
}
