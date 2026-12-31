package io.github.tgd1975.kolophon.erfassung

import io.github.tgd1975.kolophon.api.Eingabe
import io.github.tgd1975.kolophon.api.Standort
import io.github.tgd1975.kolophon.api.Zeit
import io.github.tgd1975.kolophon.erfassung.abgleich.Uhrfehler
import io.github.tgd1975.kolophon.erfassung.abgleich.Uhrkorrektur
import io.github.tgd1975.kolophon.erfassung.daten.Dateien
import io.github.tgd1975.kolophon.erfassung.daten.Zeitstempel
import io.github.tgd1975.kolophon.erfassung.daten.Zustand
import io.github.tgd1975.kolophon.erfassung.fach.Rohbilder
import kotlinx.coroutines.runBlocking
import kotlinx.serialization.json.jsonArray
import kotlinx.serialization.json.jsonObject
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

    private val roh = Rohbilder(u.dateien, u.uhr)

    private fun foto(art: String, aufnahme: String?, seite: String?) =
        roh.merke(byteArrayOf(1, 2, 3), 0, art, Standort("K03", "B2"), seite, null, false, aufnahme)

    private fun trageEin() = runBlocking {
        for (auftrag in roh.offene()) roh.verarbeite(u.speicher, auftrag) { _, _ -> u.bild("neu") }
    }

    private fun buchMitAlterVorderseite(): String = runBlocking {
        val buch = u.speicher.beginne("buch", Standort("K03", "B2"))
        u.speicher.fuegeHinzu(buch, u.bild("alt"), "vorderseite")
        buch
    }

    private fun schliesse(aufnahme: String) = runBlocking { assertTrue(u.speicher.schliesse(aufnahme)) }

    private fun stimmt(erwartet: Long, text: String) =
        assertEquals(erwartet.toDouble(), Zeit.millis(text).toDouble(), 1_500.0)

    /** Die Zeiten, wie sie beim Server ankamen. */
    private fun pruefeZeiten(aufnahme: String, begonnen: Long, aufgenommen: Long, abgeschlossen: Long) {
        val gespeichert = server.aufnahmen.getValue(aufnahme)
        stimmt(begonnen, gespeichert.anlegen.getValue("begonnen").jsonPrimitive.content)
        val abschluss = gespeichert.abschluss!!
        val bild = abschluss.getValue("bilder").jsonArray.single().jsonObject
        stimmt(aufgenommen, bild.getValue("aufgenommen").jsonPrimitive.content)
        stimmt(abgeschlossen, abschluss.getValue("abgeschlossen").jsonPrimitive.content)
    }

    /** G9: Die Berichtigung dreht nicht um, welches Foto derselben Buchseite das neuere ist. */
    @Test
    fun einWartendesNeueresFotoGewinntAuchNachNeustartUndBerichtigung() {
        u.uhr.vorlauf = STUNDE
        val wahrBegonnen = u.uhr.wahr
        val buch = buchMitAlterVorderseite()
        vergehe(60_000)
        val wahrFoto = u.uhr.wahr
        foto("buch", buch, "vorderseite")
        gib("entnommen")
        assertEquals("zeit_falsch", u.laufe().ursache)
        u.uhr.neustart()
        u.uhr.vorlauf = 0
        vergehe(60_000)
        u.laufe()

        trageEin()
        val bild = runBlocking { u.zugriff.bilder(buch) }.single()
        assertEquals(Dateien.sha256(u.bild("neu").jpeg), bild.sha256)

        vergehe(60_000)
        val wahrZu = u.uhr.wahr
        schliesse(buch)
        assertNull(u.laufe().ursache)
        pruefeZeiten(buch, wahrBegonnen, wahrFoto, wahrZu)
    }

    /** G9: Eine offene Aufnahme bleibt bis zum Abschluss, wie sie entstanden ist. */
    @Test
    fun offeneAufnahmenWerdenErstNachDemAbschlussBerichtigt() {
        u.uhr.vorlauf = STUNDE
        val wahr = u.uhr.wahr
        val buch = buchMitAlterVorderseite()
        val vorher = runBlocking { u.zugriff.aufnahme(buch)!!.begonnen to u.zugriff.bilder(buch).single().aufgenommen }
        gib("entnommen")
        u.laufe()
        u.uhr.vorlauf = 0
        vergehe(60_000)
        u.laufe()
        assertEquals(
            vorher,
            runBlocking { u.zugriff.aufnahme(buch)!!.begonnen to u.zugriff.bilder(buch).single().aufgenommen },
        )

        val wahrZu = u.uhr.wahr
        schliesse(buch)
        assertNull(u.laufe().ursache)
        pruefeZeiten(buch, wahr, wahr, wahrZu)
    }

    /** G9: Eine zweite falsche Uhr lässt die erste nicht vergessen, solange noch etwas offen ist. */
    @Test
    fun zweiFalscheUhrenNacheinanderBleibenBeideBekannt() {
        u.uhr.vorlauf = STUNDE
        val wahr = u.uhr.wahr
        val buch = buchMitAlterVorderseite()
        gib("entnommen")
        u.laufe()
        u.uhr.vorlauf = 2 * STUNDE
        vergehe(60_000)
        gib("zurueckgehalten")
        u.laufe()
        u.uhr.neustart()
        u.uhr.vorlauf = 0
        vergehe(60_000)
        u.laufe()
        val wahrZu = u.uhr.wahr
        schliesse(buch)
        assertNull(u.laufe().ursache)
        pruefeZeiten(buch, wahr, wahr, wahrZu)
    }

    /** Die Uhr einer offenen Aufnahme kann aus einem früheren Start stammen. */
    @Test
    fun offeneAufnahmeAusEinemFrueherenStartWirdBerichtigt() {
        u.uhr.vorlauf = STUNDE
        val wahr = u.uhr.wahr
        val buch = buchMitAlterVorderseite()
        u.uhr.neustart()
        vergehe(60_000)
        gib("entnommen")
        assertEquals("zeit_falsch", u.laufe().ursache)
        u.uhr.vorlauf = 0
        vergehe(60_000)
        assertNull(u.laufe().ursache)
        val wahrZu = u.uhr.wahr
        schliesse(buch)
        assertNull(u.laufe().ursache)
        pruefeZeiten(buch, wahr, wahr, wahrZu)
    }

    /** Abgeschlossen, solange die Uhr noch falsch geht, und gestellt, bevor wieder gesendet wurde. */
    @Test
    fun abschlussMitNochFalscherUhrWirdNachDemStellenBerichtigt() {
        u.uhr.vorlauf = STUNDE
        val wahr = u.uhr.wahr
        val buch = buchMitAlterVorderseite()
        u.uhr.neustart()
        vergehe(60_000)
        gib("entnommen")
        u.laufe()
        val wahrZu = u.uhr.wahr
        schliesse(buch)
        u.uhr.vorlauf = 0
        vergehe(60_000)
        assertNull(u.laufe().ursache)
        pruefeZeiten(buch, wahr, wahr, wahrZu)
    }

    /** Zwei verschieden falsche Uhren: Was beim Abschluss berichtigt wurde, wird nicht noch einmal verschoben. */
    @Test
    fun zweiFalscheUhrenUndAbschlussMitDerZweitenVerschiebenNichtsDoppelt() {
        u.uhr.vorlauf = STUNDE
        val wahr = u.uhr.wahr
        val buch = buchMitAlterVorderseite()
        gib("entnommen")
        u.laufe()
        u.uhr.neustart()
        u.uhr.vorlauf = 2 * STUNDE
        vergehe(60_000)
        gib("zurueckgehalten")
        u.laufe()
        val wahrZu = u.uhr.wahr
        schliesse(buch)
        assertEquals("zeit_falsch", u.laufe().ursache)
        u.uhr.vorlauf = 0
        vergehe(60_000)
        assertNull(u.laufe().ursache)
        pruefeZeiten(buch, wahr, wahr, wahrZu)
    }

    /** Ging die Uhr des Servers nach, war die des Handys nie falsch, auch nicht vor dem Neustart. */
    @Test
    fun ginDieServeruhrNachBleibenDieZeitenDesHandys() {
        val wahr = u.uhr.wahr
        val buch = buchMitAlterVorderseite()
        gib("entnommen")
        u.uhr.neustart()
        vergehe(60_000)
        gib("zurueckgehalten")
        server.jetzt -= STUNDE
        assertEquals("zeit_falsch", u.laufe().ursache)
        server.jetzt += STUNDE
        vergehe(60_000)
        assertNull(u.laufe().ursache)
        val gesendet = zeiten().sorted()
        assertEquals(wahr.toDouble(), gesendet[0].toDouble(), 1_500.0)
        assertEquals((wahr + 60_000).toDouble(), gesendet[1].toDouble(), 1_500.0)
        val wahrZu = u.uhr.wahr
        schliesse(buch)
        assertNull(u.laufe().ursache)
        pruefeZeiten(buch, wahr, wahr, wahrZu)
    }

    /** Auch ein Abschluss, während der Server noch nachgeht, verschiebt die richtigen Zeiten nicht. */
    @Test
    fun abschlussWaehrendDieServeruhrNachgehtVerschiebtNichts() {
        val wahr = u.uhr.wahr
        val buch = buchMitAlterVorderseite()
        u.uhr.neustart()
        vergehe(60_000)
        gib("entnommen")
        server.jetzt -= STUNDE
        u.laufe()
        vergehe(60_000)
        val wahrZu = u.uhr.wahr
        schliesse(buch)
        assertEquals("zeit_falsch", u.laufe().ursache)
        server.jetzt += STUNDE
        vergehe(60_000)
        assertNull(u.laufe().ursache)
        pruefeZeiten(buch, wahr, wahr, wahrZu)
    }

    /** Ohne Neustart zählt allein die Laufzeit: Die gemessene Abweichung wird nicht noch einmal abgezogen. */
    @Test
    fun abschlussSolangeDieUhrNochFalschGehtWirdNurEinmalBerichtigt() {
        u.uhr.vorlauf = STUNDE
        val wahr = u.uhr.wahr
        val buch = buchMitAlterVorderseite()
        gib("entnommen")
        assertEquals("zeit_falsch", u.laufe().ursache)
        vergehe(60_000)
        val wahrZu = u.uhr.wahr
        schliesse(buch)
        u.uhr.vorlauf = 0
        vergehe(60_000)
        assertNull(u.laufe().ursache)
        pruefeZeiten(buch, wahr, wahr, wahrZu)
    }

    /** Eine erste falsche Uhr, die nie beim Server gemessen wurde, bleibt auch über den Neustart bekannt. */
    @Test
    fun eineNieGemesseneErsteUhrUeberstehtDenNeustart() {
        u.uhr.vorlauf = STUNDE
        val wahr = u.uhr.wahr
        val buch = buchMitAlterVorderseite()
        u.uhr.vorlauf = 2 * STUNDE
        vergehe(60_000)
        gib("entnommen")
        u.laufe()
        u.uhr.vorlauf = 0
        vergehe(60_000)
        u.laufe()
        u.uhr.neustart()
        vergehe(60_000)
        val wahrZu = u.uhr.wahr
        schliesse(buch)
        assertNull(u.laufe().ursache)
        pruefeZeiten(buch, wahr, wahr, wahrZu)
    }

    /** G9: Ein Regalfoto, das erst nach der Berichtigung eingetragen wird, hat trotzdem die richtige Zeit. */
    @Test
    fun einSpaeterEingetragenesRegalfotoBekommtDieRichtigeZeit() {
        u.uhr.vorlauf = STUNDE
        val wahr = u.uhr.wahr
        foto("regalfoto", null, null)
        gib("entnommen")
        u.laufe()
        u.uhr.neustart()
        u.uhr.vorlauf = 0
        vergehe(60_000)
        u.laufe()
        trageEin()
        val aufnahme = runBlocking { u.zugriff.aufnahmen() }.single().id
        assertNull(u.laufe().ursache)
        pruefeZeiten(aufnahme, wahr, wahr, wahr)
    }
}

