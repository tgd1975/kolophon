package io.github.tgd1975.kolophon.erfassung

import org.junit.Assert.assertTrue
import org.junit.Assert.assertNull
import io.github.tgd1975.kolophon.erfassung.fach.Suche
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

class SucheTest {
    private val fremd = "probe-b/K05/B1"
    private val anderer = "probe-b/K06/B1"
    private val eigen = "probe-a/K03/B2"

    @Test
    fun beiFremdemEtikettBleibtDerStandortBisZurZustimmungUnveraendert() {
        val gefragt = Suche().lies(fremd, "probe-a")
        assertEquals("probe-b", gefragt.frage?.sammlung)
        assertNull(gefragt.gewaehlt)
        // Solange gefragt wird, ändert auch ein weiterer Scan nichts.
        assertNull(gefragt.lies(eigen, "probe-a").gewaehlt)
        assertEquals(Standort("K05", "B1"), gefragt.stimmeZu().gewaehlt)
        assertNull(gefragt.lehneAb().gewaehlt)
    }

    @Test
    fun abgelehntesEtikettFragtNichtGleichWieder() {
        val abgelehnt = Suche().lies(fremd, "probe-a").lehneAb()
        assertNull(abgelehnt.lies(fremd, "probe-a").frage)
        val danach = abgelehnt.lies(anderer, "probe-a").lehneAb()
        assertEquals("nach einem anderen wird wieder gefragt", "probe-b", danach.lies(fremd, "probe-a").frage?.sammlung)
    }

    @Test
    fun passendesEtikettGiltSofort() {
        assertEquals(Standort("K03", "B2"), Suche().lies(eigen, "probe-a").gewaehlt)
        assertTrue(Suche().lies("https://example.org", "probe-a").unbekannt)
    }
}
