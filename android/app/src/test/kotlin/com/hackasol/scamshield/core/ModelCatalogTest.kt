package com.hackasol.scamshield.core

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

class ModelCatalogTest {
    @Test fun defaultIsTheHostedOneB() {
        val d = ModelCatalog.byId(ModelCatalog.DEFAULT_ID)!!
        assertEquals(ModelConfig.FILENAME, d.file)
        assertEquals(ModelConfig.URL, d.url)
    }

    @Test fun recommendsTheFineTunedModelWhereItFits() {
        // 3n-E2B is not hosted yet, so every phone that can run a 1B gets the fine-tuned one (fewest false alarms).
        assertEquals(ModelCatalog.FINE_TUNED_ID, ModelCatalog.recommend(12_000, 50_000).id)
        assertEquals(ModelCatalog.FINE_TUNED_ID, ModelCatalog.recommend(6_000, 20_000).id)
    }

    @Test fun fineTunedModelIsPinnedAndUsesTheShortPrompt() {
        val ft = ModelCatalog.byId(ModelCatalog.FINE_TUNED_ID)!!
        assertEquals(64, ft.sha256!!.length)
        assertTrue(ft.url!!.startsWith("https://"))
        assertTrue(ModelCatalog.isFineTuned(ft.file))
        assertEquals(PromptStyle.SHORT, ModelCatalog.promptStyle(ft.file))
        assertFalse(ModelCatalog.isFineTuned(ModelConfig.FILENAME))
        assertFalse(ModelCatalog.isFineTuned("scamshield-llm-v1.task"))
    }

    @Test fun lowRamPhoneGetsThe270M() {
        assertEquals("gemma3-270m", ModelCatalog.recommend(3_500, 20_000).id)
    }

    @Test fun fallsBackToSmallestHostedWhenNothingFits() {
        assertEquals(ModelCatalog.all.first { it.url != null }.id, ModelCatalog.recommend(2_000, 100).id)
    }

    @Test fun unknownRamDoesNotHideTheBestHosted() {
        assertEquals(ModelCatalog.FINE_TUNED_ID, ModelCatalog.recommend(0, 0).id)
    }

    @Test fun scamShieldLlmIsListedAndHostedButNotTheDefault() {
        val s = ModelCatalog.byId(ModelCatalog.SCAMSHIELD_LLM_ID)!!
        assertEquals("scamshield-llm-v1.task", s.file)
        assertTrue(s.url!!.contains("/ScamShieldLLM-v1/"))
        assertEquals(s, ModelCatalog.byFile("scamshield-llm-v1.task"))
        // v1 is the base 1B renamed; listed before it, so it is never the recommendation.
        assertTrue(ModelCatalog.all.indexOf(s) < ModelCatalog.all.indexOfFirst { it.id == ModelCatalog.DEFAULT_ID })
        assertEquals(ModelCatalog.FINE_TUNED_ID, ModelCatalog.recommend(8_000, 20_000).id)
    }

    @Test fun fitsChecksRamAndStorage() {
        val oneB = ModelCatalog.byId(ModelCatalog.DEFAULT_ID)!!
        assertTrue(ModelCatalog.fits(oneB, 4_000, 800))
        assertFalse(ModelCatalog.fits(oneB, 3_000, 800))
        assertFalse(ModelCatalog.fits(oneB, 8_000, 600))
    }
}
