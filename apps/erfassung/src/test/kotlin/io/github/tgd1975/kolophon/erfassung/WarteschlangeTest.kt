package io.github.tgd1975.kolophon.erfassung

import io.github.tgd1975.kolophon.api.Eingabe
import io.github.tgd1975.kolophon.api.Standort
import io.github.tgd1975.kolophon.erfassung.NachgestellterServer.Stoerung
import io.github.tgd1975.kolophon.erfassung.abgleich.Ergebnis
import io.github.tgd1975.kolophon.erfassung.daten.Zustand
import kotlinx.coroutines.runBlocking
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.contentOrNull
import kotlinx.serialization.json.jsonArray
import kotlinx.serialization.json.jsonObject
import kotlinx.serialization.json.jsonPrimitive
import okhttp3.mockwebserver.MockResponse
import org.junit.After
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.RobolectricTestRunner
import java.io.File

private const val BUCH = "00000000-0000-4000-8000-0000000000b1"

@RunWith(RobolectricTestRunner::class)
class WarteschlangeTest {
    private val u = Umgebung()
    private val server = u.server

    @After fun ende() = u.ende()

    private fun aufnahmen() = runBlocking { u.zugriff.aufnahmen() }

    private fun bilder(aufnahme: String) = runBlocking { u.zugriff.bilder(aufnahme) }

    private fun ereignisse() = runBlocking { u.zugriff.ereignisse() }

    private fun gib(eingabe: Eingabe) = runBlocking { u.speicher.gib(eingabe) }

    private fun originale(aufnahme: String) = bilder(aufnahme).mapNotNull { it.datei }.filter { File(it).exists() }

    @Test
    fun reihenfolgeAnlegenBilderAbschlussUndDasOriginalBleibtBisZurBestaetigung() {
        val id = u.aufnahme(bilder = 2, art = "kasten", standort = Standort("K03"))
        assertEquals(2, originale(id).size)
        assertEquals(Ergebnis.FERTIG, u.laufe().ergebnis)
        val bildAufrufe = bilder(id).map { "PUT /v1/captures/$id/bilder/${it.id}" }
        assertEquals(
            listOf("POST /v1/captures") + bildAufrufe + "POST /v1/captures/$id/abschluss",
            server.anfragen.filter { "captures" in it },
        )
        val abschluss = server.aufnahmen.getValue(id).abschluss!!
        assertEquals(
            bilder(id).map { it.id },
            abschluss.getValue("bilder").jsonArray.map { it.jsonObject.getValue("bild").jsonPrimitive.content },
        )
        assertTrue(aufnahmen().single().fertig)
        assertEquals(emptyList<String>(), originale(id))
        assertTrue("Vorschau bleibt zum Antippen", bilder(id).all { File(it.vorschau).exists() })
    }

    @Test
    fun eineOffeneAufnahmeGehtNochNichtHinaus() {
        runBlocking {
            val id = u.speicher.beginne("kasten", Standort("K03"))
            u.speicher.fuegeHinzu(id, u.bild())
        }
        u.laufe()
        assertTrue(server.aufnahmen.isEmpty())
    }

    /** Anders als ganz ohne Netz: Der Abgleich kommt bis zum Senden, der Server bekommt davon nichts. */
    @Test
    fun brichtDasNetzErstBeimSendenDerEingabenWegBleibtJedeArtInDerSchlange() {
        val eingaben = listOf(
            Eingabe.AusgabeBestaetigt(BUCH, BUCH),
            Eingabe.AngabeKorrigiert(BUCH, "titel", JsonPrimitive("Ein erfundener Titel")),
            Eingabe.IsbnGescannt("9783000000010", exemplar = BUCH),
            Eingabe.Freigegeben("K03", "B2", listOf(Eingabe.Gesehen(BUCH, null))),
            Eingabe.Vorgemerkt(exemplar = BUCH),
            Eingabe.EntscheidungBesonders(BUCH, "behalten", listOf("persoenlich")),
            Eingabe.StatusGeaendert(BUCH, "entnommen"),
            Eingabe.StandortGeaendert(BUCH, Standort("K03")),
            Eingabe.AnkaufGemeldet(BUCH, true),
            Eingabe.PaketZugeordnet(BUCH, "P1"),
            Eingabe.DochZweiBuecher(BUCH),
            Eingabe.UmstellungGeklaert(BUCH, null),
        )
        eingaben.forEach(::gib)
        server.stoerung = { aufruf -> Stoerung.VERBINDUNG_WEG.takeIf { aufruf == "POST /v1/events" } }
        assertEquals(Ergebnis.SPAETER, u.laufe().ergebnis)
        assertTrue(server.ereignisse.isEmpty())
        assertEquals(eingaben.map { it.art }, ereignisse().filter { it.zustand == Zustand.WARTET }.map { it.art })

        server.stoerung = { null }
        assertEquals(Ergebnis.FERTIG, u.laufe().ergebnis)
        assertEquals(
            eingaben.map { it.art },
            server.ereignisse.values.map { it.getValue("art").jsonPrimitive.content },
        )
    }

    @Test
    fun netzausfallVerliertNichtsUndSpaeterGehtEsWeiter() {
        val id = u.aufnahme(bilder = 3)
        gib(Eingabe.Vorgemerkt(exemplar = BUCH))
        server.netzAus = true
        val lauf = u.laufe()
        assertEquals(Ergebnis.SPAETER, lauf.ergebnis)
        assertEquals("kein_netz", lauf.ursache)
        assertEquals(3, originale(id).size)
        assertEquals(Zustand.WARTET, ereignisse().single().zustand)
        server.netzAus = false
        assertEquals(Ergebnis.FERTIG, u.laufe().ergebnis)
        assertEquals(3, server.aufnahmen.getValue(id).bilder.size)
        assertEquals(1, server.ereignisse.size)
    }

    @Test
    fun abbruchMittenImUploadSetztBeimFehlendenBildFortAuchNachNeustart() {
        val id = u.aufnahme(bilder = 3)
        var bildNr = 0
        server.stoerung = { if (it.startsWith("PUT") && ++bildNr == 2) Stoerung.VERBINDUNG_WEG else null }
        assertEquals(Ergebnis.SPAETER, u.laufe().ergebnis)
        assertEquals(listOf(true, false, false), bilder(id).map { it.hochgeladen })
        server.stoerung = { null }
        server.anfragen.clear()
        u.neustartDerApp()
        assertEquals(Ergebnis.FERTIG, u.laufe().ergebnis)
        assertEquals(2, server.anfragen.count { it.startsWith("PUT") })
        assertTrue(aufnahmen().single().fertig)
    }

    @Test
    fun neustartBehaeltAufnahmenUndEingaben() {
        val id = u.aufnahme(bilder = 2)
        gib(Eingabe.StatusGeaendert(BUCH, "entnommen"))
        u.neustartDerApp()
        assertEquals(listOf(id), aufnahmen().map { it.id })
        assertEquals(1, ereignisse().size)
        u.laufe()
        assertTrue(aufnahmen().single().fertig)
        assertEquals(1, server.ereignisse.size)
    }

    @Test
    fun verloreneAntwortenFuehrenZuNichtsDoppeltem() {
        val id = u.aufnahme(bilder = 1)
        gib(Eingabe.AnkaufGemeldet(BUCH, true))
        val verloren = mutableSetOf<String>()
        // Jeder schreibende Aufruf wird einmal ausgeführt, ohne dass die App es erfährt.
        server.stoerung = { aufruf ->
            if (!aufruf.startsWith("GET") && verloren.add(aufruf)) Stoerung.ANTWORT_VERLOREN else null
        }
        repeat(8) { u.laufe() }
        assertTrue(aufnahmen().single().fertig)
        assertEquals(1, server.aufnahmen.size)
        assertEquals(1, server.aufnahmen.getValue(id).bilder.size)
        assertEquals(1, server.ereignisse.size)
        assertEquals(listOf(Zustand.GESENDET), ereignisse().map { it.zustand })
        assertEquals(4, verloren.size)
    }

    @Test
    fun serverfehlerUndZuVieleAnfragenWerdenSpaeterWiederholt() {
        val erste = u.aufnahme()
        val zweite = u.aufnahme()
        for ((status, code) in listOf(500 to "intern", 503 to "nicht_bereit", 429 to "zu_viele_anfragen")) {
            server.stoerung = { if (it == "POST /v1/captures") server.fehler(status, code) else null }
            val lauf = u.laufe()
            assertEquals(Ergebnis.SPAETER, lauf.ergebnis)
            assertEquals(code, lauf.ursache)
            assertTrue(aufnahmen().none { it.endgueltig })
        }
        server.stoerung = { null }
        u.laufe()
        assertEquals("die Reihenfolge bleibt", listOf(erste, zweite), server.aufnahmen.keys.toList())
    }

    @Test
    fun antwortOhneKoerperNachVertragIstKeinEndgueltigerFehler() {
        u.aufnahme()
        server.stoerung = { MockResponse().setResponseCode(404).setBody("<html></html>") }
        assertEquals(Ergebnis.SPAETER, u.laufe().ergebnis)
        assertFalse(aufnahmen().single().endgueltig)
    }

    @Test
    fun ungueltigerSchluesselHaeltAllesAnOhneVerlust() {
        val id = u.aufnahme()
        val lauf = runBlocking { u.abgleich(schluessel = "falsch").laufe() }
        assertEquals(Ergebnis.ANGEHALTEN, lauf.ergebnis)
        assertEquals("nicht_angemeldet", lauf.ursache)
        assertEquals(1, originale(id).size)
    }

    @Test
    fun fremdeSammlungBekommtNichts() {
        u.aufnahme()
        gib(Eingabe.Vorgemerkt(exemplar = BUCH))
        server.sammlung = "probe-b"
        val lauf = u.laufe()
        assertEquals(Ergebnis.ANGEHALTEN, lauf.ergebnis)
        assertEquals("sammlung_falsch", lauf.ursache)
        assertTrue(server.aufnahmen.isEmpty() && server.ereignisse.isEmpty())
    }

    @Test
    fun endgueltigAbgelehntesBildHaeltDieUebrigenNichtAuf() {
        for ((status, code) in listOf(413 to "zu_gross", 415 to "typ_nicht_unterstuetzt", 422 to "ortsdaten_enthalten")) {
            val kaputt = u.aufnahme()
            val heil = u.aufnahme()
            server.stoerung = { if (it.startsWith("PUT /v1/captures/$kaputt")) server.fehler(status, code) else null }
            assertEquals(Ergebnis.FERTIG, u.laufe().ergebnis)
            val zeile = aufnahmen().first { it.id == kaputt }
            assertTrue(zeile.endgueltig)
            assertEquals(code, zeile.grund)
            assertEquals(1, originale(kaputt).size)
            assertTrue(aufnahmen().first { it.id == heil }.fertig)
            server.anfragen.clear()
            u.laufe()
            assertTrue("nicht von selbst noch einmal", server.anfragen.none { kaputt in it })
        }
    }

    @Test
    fun erneutVersuchenUndVerwerfenNurAufWunsch() {
        val id = u.aufnahme()
        server.stoerung = { if (it.startsWith("PUT")) server.fehler(413, "zu_gross") else null }
        u.laufe()
        server.stoerung = { null }
        runBlocking { u.speicher.erneut(id) }
        u.laufe()
        assertTrue(aufnahmen().single().fertig)
        val weg = u.aufnahme()
        val pfade = originale(weg)
        runBlocking { u.speicher.verwerfe(weg) }
        assertEquals(listOf(id), aufnahmen().map { it.id })
        assertTrue(pfade.none { File(it).exists() })
    }

    @Test
    fun falschePruefsummeWirdDreimalVersucht() {
        u.aufnahme()
        server.stoerung = { if (it.startsWith("PUT")) server.fehler(422, "pruefsumme_falsch") else null }
        assertEquals(Ergebnis.SPAETER, u.laufe().ergebnis)
        assertEquals(Ergebnis.SPAETER, u.laufe().ergebnis)
        u.laufe()
        assertTrue(aufnahmen().single().endgueltig)
    }

    @Test
    fun fehlendeBilderWerdenNachgereicht() {
        val id = u.aufnahme(bilder = 2)
        var einmal = true
        server.stoerung = { aufruf ->
            if (einmal && aufruf.endsWith("abschluss")) {
                einmal = false
                server.fehler(409, "unvollstaendig", listOf(bilder(id)[1].id))
            } else {
                null
            }
        }
        assertEquals(Ergebnis.FERTIG, u.laufe().ergebnis)
        assertEquals(3, server.anfragen.count { it.startsWith("PUT") })
        assertTrue(aufnahmen().single().fertig)
    }

    @Test
    fun aufnahmeDieDerServerVergessenHatWirdNeuAngelegt() {
        val id = u.aufnahme(bilder = 2)
        var bildNr = 0
        server.stoerung = { if (it.startsWith("PUT") && ++bildNr == 2) Stoerung.VERBINDUNG_WEG else null }
        u.laufe()
        server.aufnahmen.clear()
        server.stoerung = { null }
        u.laufe()
        assertEquals(2, server.aufnahmen.getValue(id).bilder.size)
        assertTrue(aufnahmen().single().fertig)
    }

    @Test
    fun endgueltigeGruendeNehmenDasEreignisAusDerSchlange() {
        for (grund in listOf("schema", "inhalt_abweichend", "zweck_falsch", "vorgemerkt", "isbn_ungueltig")) {
            server.ablehnen["ankauf_gemeldet"] = grund
            gib(Eingabe.AnkaufGemeldet(BUCH, true))
            u.laufe()
            val zeile = ereignisse().last()
            assertEquals(Zustand.ABGELEHNT, zeile.zustand)
            assertEquals(grund, zeile.grund)
        }
        server.stapel.clear()
        u.laufe()
        assertTrue("abgelehnte gehen nicht noch einmal hinaus", server.stapel.isEmpty())
        runBlocking { u.speicher.vergiss(ereignisse().first().kennung) }
        assertEquals(4, ereignisse().size)
    }

    @Test
    fun spaetereGruendeBehaltenDasEreignis() {
        for (grund in listOf("geraet_falsch", "sammlung_falsch")) {
            server.ablehnen["status_geaendert"] = grund
            if (ereignisse().isEmpty()) gib(Eingabe.StatusGeaendert(BUCH, "entnommen"))
            u.laufe()
            assertEquals(Zustand.WARTET, ereignisse().single().zustand)
            assertEquals(grund, ereignisse().single().grund)
        }
        server.ablehnen.clear()
        u.laufe()
        assertEquals(Zustand.GESENDET, ereignisse().single().zustand)
        assertNull(ereignisse().single().grund)
    }

    @Test
    fun stapelHaltenDieGrenzenEin() {
        repeat(620) { gib(Eingabe.StatusGeaendert(BUCH, "entnommen")) }
        u.laufe()
        assertEquals(listOf(500, 120), server.stapel)
        server.jsonBytes = 1_000
        server.stapel.clear()
        repeat(7) { gib(Eingabe.StatusGeaendert(BUCH, "entnommen")) }
        u.laufe()
        assertEquals(7, server.stapel.sum())
        assertTrue(server.stapel.size > 1)
    }

    @Test
    fun grosseFreigabeWirdAufMehrereEreignisseVerteilt() {
        val viele = List(450) { Eingabe.Gesehen("00000000-0000-4000-8000-%012d".format(it), null) }
        gib(Eingabe.Freigegeben("K03", "B2", viele))
        assertEquals(3, ereignisse().size)
        u.laufe()
        assertEquals(3, server.ereignisse.size)
    }

    @Test
    fun eingabenGehenVorDenBildern() {
        u.aufnahme()
        gib(Eingabe.Vorgemerkt(exemplar = BUCH))
        u.laufe()
        assertTrue(server.anfragen.indexOf("POST /v1/events") < server.anfragen.indexOf("POST /v1/captures"))
    }

    /** T11: Eine ersetzte Seite geht einmal hinaus, der Barcode mit der Rückseite. */
    @Test
    fun barcodeUndErsetzteSeiteStehenImAbschluss() {
        val id = runBlocking {
            val a = u.speicher.beginne("buch", Standort("K03"))
            u.speicher.fuegeHinzu(a, u.bild(), "vorderseite")
            u.speicher.fuegeHinzu(a, u.bild(), "rueckseite")
            u.speicher.fuegeHinzu(a, u.bild(), "rueckseite")
            u.speicher.setzeBarcode(a, "9783000000010")
            u.speicher.schliesse(a)
            a
        }
        u.laufe()
        val bilder = server.aufnahmen.getValue(id).abschluss!!.getValue("bilder").jsonArray.map { it.jsonObject }
        assertEquals(listOf("vorderseite", "rueckseite"), bilder.map { it.getValue("seite").jsonPrimitive.content })
        assertEquals(listOf(null, "9783000000010"), bilder.map { it["barcode"]?.jsonPrimitive?.contentOrNull })
        assertEquals(2, server.aufnahmen.getValue(id).bilder.size)
    }

    /** Der Server kennt die Aufnahme schon mit anderen Angaben, etwa nach berichtigter Uhr. */
    private fun schonAngelegtMit(id: String, feld: String, wert: String) {
        server.stoerung = { if (it == "POST /v1/captures") Stoerung.ANTWORT_VERLOREN else null }
        u.laufe()
        server.stoerung = { null }
        val bisher = server.aufnahmen.getValue(id).anlegen
        server.aufnahmen[id] = NachgestellterServer.Aufnahme(JsonObject(bisher + (feld to JsonPrimitive(wert))))
    }

    /** T13 */
    @Test
    fun konfliktBeimAnlegenDerselbenAufnahmeGehtWeiter() {
        val id = u.aufnahme()
        schonAngelegtMit(id, "begonnen", "2023-01-01T00:00:00Z")
        u.laufe()
        assertTrue(aufnahmen().single().fertig)
        assertEquals(1, server.aufnahmen.getValue(id).bilder.size)
    }

    @Test
    fun konfliktMitAndererArtHaeltDieAufnahmeAn() {
        val id = u.aufnahme()
        schonAngelegtMit(id, "art", "kasten")
        u.laufe()
        assertTrue(aufnahmen().single().endgueltig)
        assertEquals("konflikt", aufnahmen().single().grund)
        assertEquals(0, server.aufnahmen.getValue(id).bilder.size)
    }
}
