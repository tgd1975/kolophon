package io.github.tgd1975.kolophon.erfassung

import io.github.tgd1975.kolophon.erfassung.ui.datumText
import io.github.tgd1975.kolophon.erfassung.ui.quelleText
import io.github.tgd1975.kolophon.erfassung.ui.spracheText
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test
import java.time.LocalDateTime
import java.time.ZoneId

class TexteTest {
    /** Österreichisches Deutsch: Jänner, nicht Januar. */
    @Test
    fun derErsteMonatHeisstJaenner() {
        val millis = LocalDateTime.of(2027, 1, 5, 9, 30).atZone(ZoneId.systemDefault()).toInstant().toEpochMilli()
        val text = datumText(millis)
        assertTrue(text, text.startsWith("5. Jän") && text.endsWith("09:30"))
    }

    @Test
    fun kuerzelSindAusgeschrieben() {
        assertEquals("Deutsch", spracheText("de"))
        assertEquals("Deutsche Nationalbibliothek", quelleText("dnb"))
        assertEquals("K10plus", quelleText("k10plus"))
        assertEquals("Bibliothèque nationale de France", quelleText("bnf"))
        assertEquals("FantLab", quelleText("fantlab"))
        assertEquals("von Hand", quelleText("hand"))
    }
}
