package com.hackasol.scamshield.core

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

/** A base (not fine-tuned) model's alarm is only believed when rules back it, or as SUSPICIOUS when it is very sure. */
class BaseModelGuardTest {
    private fun base(l: Label, c: Double, t: ScamType? = null) = LlmResult(l, c, "base says", t)
    private fun decide(text: String, llm: LlmResult?) = Pipeline.decide(text, RuleScorer.score(text), llm, emptyList())

    @Test fun baseModelCannotCallAnOrdinaryMessageAScam() {
        val f = decide("Bhai kal movie chalein? 7 baje ka show hai", base(Label.SCAM, 0.8, ScamType.OTHER))
        assertEquals(Label.SAFE, f.label)
        assertEquals(null, f.scamType)
        assertFalse("a SAFE verdict must not carry the model's scam reason", f.reason == "base says")
    }

    @Test fun aLabelTheRulesRaisedDoesNotShowTheModelsSafeReason() {
        val text = "Sir aapke phone pe ek OTP aaya hoga, woh jaldi bata dijiye"
        val f = decide(text, LlmResult(Label.SAFE, 0.9, "Normal conversation", null, fineTuned = true))
        assertTrue(f.label != Label.SAFE)
        assertFalse("a warning must not say 'Normal conversation'", f.reason == "Normal conversation")
        assertTrue(f.reason.isNotBlank())
    }

    @Test fun baseModelSuspiciousAloneIsDropped() {
        assertEquals(Label.SAFE, decide("Team meeting moved to 4 pm", base(Label.SUSPICIOUS, 0.95)).label)
    }

    @Test fun veryConfidentBaseScamAloneIsOnlySuspicious() {
        assertEquals(Label.SUSPICIOUS, decide("hello sir how are you", base(Label.SCAM, 0.97)).label)
    }

    @Test fun baseModelStillDecidesWhenRulesAgreeSomethingIsOff() {
        val text = "Sir aapke phone pe ek OTP aaya hoga, woh jaldi bata dijiye"
        assertTrue(RuleScorer.score(text).label != Label.SAFE)
        assertEquals(Label.SCAM, decide(text, base(Label.SCAM, 0.9, ScamType.OTP)).label)
    }

    @Test fun fineTunedModelIsTrustedAlone() {
        val ft = LlmResult(Label.SCAM, 0.9, "ft says", ScamType.KYC, fineTuned = true)
        assertEquals(Label.SCAM, decide("Your account needs attention, reply now", ft).label)
    }

    @Test fun fineTunedFilesAreRecognisedByName() {
        assertTrue(ModelCatalog.isFineTuned("scamshield-gemma3-1b-ft-v2.task"))
        assertTrue(ModelCatalog.isFineTuned("qwen-FT.task"))
        assertFalse(ModelCatalog.isFineTuned("gemma3-1b-it-int4.task"))
        assertFalse(ModelCatalog.isFineTuned("scamshield-llm-v1.task"))   // v1 is the base Gemma file renamed
        assertFalse(ModelCatalog.isFineTuned("software.task"))
        assertFalse(ModelCatalog.isFineTuned(null))
        assertEquals(PromptStyle.SHORT, ModelCatalog.promptStyle("scamshield-gemma3-1b-ft-v2.task"))
        assertEquals(PromptStyle.FEWSHOT, ModelCatalog.promptStyle("gemma3-1b-it-int4.task"))
    }

    @Test fun shortPromptMatchesThePythonTrainingFormat() {
        val p = GemmaPrompt.build("hi \"there\"", emptyList(), GemmaPrompt.CALL_CONTEXT_LABEL, PromptStyle.SHORT)
        assertEquals(
            "Classify the Indian call or message STATEMENT as SAFE, SUSPICIOUS or SCAM with scam_type (NONE for SAFE). " +
                "Answer with one line of JSON.\nSTATEMENT: \"hi 'there'\"\n", p)
        val withCtx = GemmaPrompt.build("x", listOf("a", "b", "c"), "Known context", PromptStyle.SHORT)
        assertTrue(withCtx.endsWith("\nKnown context: \"b\" | \"c\"\nSTATEMENT: \"x\"\n"))
    }
}
