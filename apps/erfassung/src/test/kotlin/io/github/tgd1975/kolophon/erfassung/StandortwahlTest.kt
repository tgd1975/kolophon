package io.github.tgd1975.kolophon.erfassung

import io.github.tgd1975.kolophon.api.Standort
import io.github.tgd1975.kolophon.erfassung.fach.Scan
import io.github.tgd1975.kolophon.erfassung.fach.deute
import org.junit.Assert.assertEquals
import org.junit.Test

class StandortwahlTest {
    @Test
    fun einEtikettDerAktivenSammlungGiltSofort() {
        assertEquals(Scan.Passt(Standort("K03", "B2")), deute("probe-a/K03/B2", "probe-a"))
        assertEquals(Scan.Passt(Standort("K03")), deute("probe-a/K03", "probe-a"))
    }

    @Test
    fun beiEinerAnderenSammlungWirdNachgefragt() {
        assertEquals(Scan.AndereSammlung("probe-b", Standort("K03", "B2")), deute("probe-b/K03/B2", "probe-a"))
        assertEquals(Scan.AndereSammlung("probe-b", Standort("K03")), deute("probe-b/K03", null))
    }

    @Test
    fun andereCodesSindKeinStandort() {
        assertEquals(Scan.KeinEtikett, deute("https://example.org/etwas", "probe-a"))
        assertEquals(Scan.KeinEtikett, deute("9780000000002", "probe-a"))
    }
}
