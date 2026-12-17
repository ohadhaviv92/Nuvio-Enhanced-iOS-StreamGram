package com.nuvio.app.features.streamgram

import com.nuvio.app.core.logging.InAppLogger
import kotlin.test.Test
import kotlin.test.assertFalse
import kotlin.test.assertTrue

class EmbeddedStreamGramPolicyTest {
    @Test
    fun `only the embedded loopback endpoint receives local addon treatment`() {
        assertTrue(isEmbeddedStreamGramUrl("http://127.0.0.1:8770/private-account/manifest.json"))
        listOf(
            "https://example.com/private-account/manifest.json",
            "http://127.0.0.1:3000/private-account/manifest.json",
            "http://127.0.0.1:8770.evil.test/private-account/manifest.json",
            "http://127.0.0.1:8770/private-account/other/manifest.json",
            "http://127.0.0.1:8770/private-account/manifest.json?override=true",
        ).forEach { assertFalse(isEmbeddedStreamGramUrl(it), it) }
    }

    @Test
    fun `diagnostics never expose the embedded account credential in a URL path`() {
        val credential = "secret-account-token"
        val redacted = InAppLogger.redactUrl("http://127.0.0.1:8770/$credential/stream/movie/tt0133093.json?password=secret")
        assertFalse(credential in redacted)
        assertFalse("password" in redacted)
        assertTrue("127.0.0.1:8770" in redacted)
    }
}
