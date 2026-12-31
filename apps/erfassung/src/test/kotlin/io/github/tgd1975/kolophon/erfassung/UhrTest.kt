package io.github.tgd1975.kolophon.erfassung

import io.github.tgd1975.kolophon.api.Eingabe
import io.github.tgd1975.kolophon.api.Standort
import io.github.tgd1975.kolophon.api.Zeit
import io.github.tgd1975.kolophon.erfassung.abgleich.Uhrfehler
import io.github.tgd1975.kolophon.erfassung.abgleich.Uhrkorrektur
import io.github.tgd1975.kolophon.erfassung.daten.Zeitstempel
import io.github.tgd1975.kolophon.erfassung.daten.Zustand
import kotlinx.coroutines.runBlocking
import kotlinx.serialization.json.jsonPrimitive
import org.junit.After
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.RobolectricTestRunner

private const val BUCH = "00000000-0000-4000-8000-0000000000b1"
private const val STUNDE = 3_600_000L

class UhrkorrekturTest {
    private val jetzt = Zeitstempel(wand = 10_000_000, basis = 9_000_000, start = 2)

    @Test
    fun imSelbenStartZaehltDieLaufzeit() {
        val falsch = Zeitstempel(wand = 9_900_000 + STUNDE, basis = 9_000_000 + STUNDE, start = 2)
        assertEquals(9_900_000, Uhrkorrektur.berichtige(falsch, null, jetzt, null))
        val richtig = Zeitstempel(wand = 9_800_000, basis = 9_000_500, start = 2)
        assertEquals("kleine Sprünge bleiben", 9_800_000, Uhrkorrektur.berichtige(richtig, null, jetzt, null))
    }

    @Test
    fun nachEinemNeustartZaehltDieGemesseneAbweichung() {
        val alt = Zeitstempel(wand = 5_000_000 + STUNDE, basis = 1_000 + STUNDE, start = 1)
        assertEquals(5_000_000, Uhrkorrektur.berichtige(alt, STUNDE, jetzt, null))
        val fehler = Uhrfehler(STUNDE, 1_000 + STUNDE, 1)
        assertEquals(5_000_000, Uhrkorrektur.berichtige(alt, null, jetzt, fehler))
        val davor = Zeitstempel(wand = 4_000_000, basis = 1_000, start = 1)
        assertEquals("vor dem Verstellen entstanden", 4_000_000, Uhrkorrektur.berichtige(davor, null, jetzt, fehler))
    }

    @Test
    fun betroffenIstNurWasMitDerFalschenUhrEntstand() {
        val server = jetzt.wand - STUNDE
        assertEquals(STUNDE, Uhrkorrektur.betroffen(jetzt, jetzt, server))
        assertNull(Uhrkorrektur.betroffen(Zeitstempel(server - 1_000, 9_000_000 - STUNDE, 2), jetzt, server))
        assertTrue(Uhrkorrektur.istRichtig(jetzt, jetzt.wand + 30_000))
        assertTrue(!Uhrkorrektur.istRichtig(jetzt, server))
    }
}

/** Regeln aus contracts/README.md, „Aufnahme" und „Ereignisse": zeit_falsch. */
@RunWith(RobolectricTestRunner::class)
class FalscheUhrTest {
    private val u = Umgebung()
    private val server = u.server

    @After fun ende() = u.ende()

    private fun gib(status: String) = runBlocking { u.speicher.gib(Eingabe.StatusGeaendert(BUCH, status)) }

    private fun ereignisse() = runBlocking { u.zugriff.ereignisse() }

    private fun zeiten() = server.ereignisse.values.map { Zeit.millis(it.getValue("zeitpunkt").jsonPrimitive.content) }

    private fun vergehe(ms: Long) {
        u.uhr.vergehe(ms)
        server.jetzt += ms
    }

    @Test
    fun vorgehendeUhrWirdGezeigtUndSpaeterMitDerselbenAbweichungBerichtigt() {
        u.uhr.vorlauf = STUNDE
        val erste = u.uhr.wahr
        gib("entnommen")
        vergehe(60_000)
        gib("zurueckgehalten")
        val lauf = u.laufe()
        assertEquals("zeit_falsch", lauf.ursache)
        assertEquals(listOf(Zustand.WARTET, Zustand.WARTET), ereignisse().map { it.zustand })
        assertTrue(ereignisse().all { it.grund == "zeit_falsch" })
        val kennungen = ereignisse().map { it.kennung }

        // Noch eine Eingabe mit falscher Uhr, dann wird sie richtig gestellt.
        vergehe(60_000)
        gib("entnommen")
        u.uhr.vorlauf = 0
        vergehe(60_000)
        assertNull(u.laufe().ursache)
        assertEquals(kennungen, server.ereignisse.keys.toList().take(2))
        val gesendet = zeiten()
        assertEquals(3, gesendet.size)
        for ((i, zeit) in gesendet.withIndex()) assertEquals((erste + i * 60_000).toDouble(), zeit.toDouble(), 1_500.0)
    }

    @Test
    fun uhrVorDemErstenKontaktBerichtigt() {
        u.uhr.vorlauf = STUNDE
        val wahr = u.uhr.wahr
        gib("entnommen")
        u.uhr.vorlauf = 0
        vergehe(10_000)
        u.laufe()
        assertEquals(Zustand.GESENDET, ereignisse().single().zustand)
        assertEquals(wahr.toDouble(), zeiten().single().toDouble(), 1_500.0)
    }

    @Test
    fun richtigeEingabenBleibenUnveraendert() {
        val frueh = u.uhr.wahr
        gib("entnommen")
        u.uhr.vorlauf = STUNDE
        vergehe(60_000)
        gib("zurueckgehalten")
        server.netzAus = true
        u.laufe()
        server.netzAus = false
        u.laufe()
        u.uhr.vorlauf = 0
        u.laufe()
        val gesendet = zeiten().sorted()
        assertEquals(frueh, gesendet[0])
        assertEquals((frueh + 60_000).toDouble(), gesendet[1].toDouble(), 1_500.0)
    }

    @Test
    fun neustartZwischenAblehnungUndRichtigstellen() {
        u.uhr.vorlauf = STUNDE
        val wahr = u.uhr.wahr
        gib("entnommen")
        u.laufe()
        u.uhr.neustart()
        u.uhr.vorlauf = 0
        vergehe(2 * STUNDE)
        u.neustartDerApp()
        u.laufe()
        assertEquals(wahr.toDouble(), zeiten().single().toDouble(), 1_500.0)
    }

    @Test
    fun aufnahmenBehaltenIhreFotosUndWerdenBerichtigt() {
        u.uhr.vorlauf = STUNDE
        val wahr = u.uhr.wahr
        val id = u.aufnahme(standort = Standort("K03", "B2"))
        assertEquals("zeit_falsch", u.laufe().ursache)
        val zeile = runBlocking { u.zugriff.aufnahmen() }.single()
        assertEquals("zeit_falsch", zeile.grund)
        assertTrue(!zeile.endgueltig)
        u.uhr.vorlauf = 0
        vergehe(5_000)
        u.laufe()
        val gespeichert = server.aufnahmen.getValue(id)
        val begonnen = Zeit.millis(gespeichert.anlegen.getValue("begonnen").jsonPrimitive.content)
        assertEquals(wahr.toDouble(), begonnen.toDouble(), 1_500.0)
        assertTrue(runBlocking { u.zugriff.aufnahmen() }.single().fertig)
    }
}
