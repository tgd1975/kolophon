package io.github.tgd1975.kolophon.erfassung

import io.github.tgd1975.kolophon.api.Eingabe
import io.github.tgd1975.kolophon.api.Zeit
import io.github.tgd1975.kolophon.api.test.Vertrag
import io.github.tgd1975.kolophon.erfassung.abgleich.Ergebnis
import io.github.tgd1975.kolophon.erfassung.daten.Dateien
import io.github.tgd1975.kolophon.erfassung.daten.Quelle
import io.github.tgd1975.kolophon.erfassung.ui.beobachte
import kotlinx.coroutines.flow.first
import kotlinx.coroutines.runBlocking
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonNull
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.jsonArray
import kotlinx.serialization.json.jsonObject
import kotlinx.serialization.json.jsonPrimitive
import org.junit.After
import org.junit.Assert.assertArrayEquals
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.RobolectricTestRunner

@RunWith(RobolectricTestRunner::class)
class AbholenTest {
    private val u = Umgebung()
    private val server = u.server

    @After fun ende() = u.ende()

    private fun meldung(nummer: Long, stelle: Int, geloescht: Boolean = false): JsonObject {
        val kennung = "00000000-0000-4000-8000-%012d".format(stelle)
        val daten = """{"aufnahme":"$kennung","bild":"$kennung","stand":"wartet","buecher":null,"meldung":null}"""
        return JsonObject(
            mapOf(
                "nummer" to JsonPrimitive(nummer),
                "zeitpunkt" to JsonPrimitive(Zeit.text(1_700_000_000_000)),
                "art" to JsonPrimitive("foto"),
                "kennung" to JsonPrimitive(kennung),
                "geloescht" to JsonPrimitive(geloescht),
                "daten" to if (geloescht) JsonNull else Json.parseToJsonElement(daten).jsonObject,
            ),
        )
    }

    private fun eintraege() = runBlocking { u.zugriff.eintraege() }.filter { it.quelle == Quelle.RUECKMELDUNG }

    private fun lies(name: String) = runBlocking { u.zugriff.lies(name) }

    @Test
    fun seitenweiseSpaetereErsetzenUndGeloeschteVerschwinden() {
        server.seitengroesse = 2
        server.rueckmeldungen += listOf(meldung(1, 1), meldung(2, 2), meldung(3, 3), meldung(4, 1))
        u.laufe()
        assertEquals(3, eintraege().size)
        assertEquals(4L, eintraege().first { it.kennung.endsWith("001") }.nummer)
        assertTrue(eintraege().all { it.neu })
        runBlocking { u.zugriff.allesGesehen() }
        server.rueckmeldungen += meldung(5, 2, geloescht = true)
        server.anfragen.clear()
        u.laufe()
        assertEquals(2, eintraege().size)
        assertTrue(eintraege().none { it.neu })
        assertEquals("nur ab der letzten Nummer", 1, server.anfragen.count { it == "GET /v1/results" })
    }

    @Test
    fun neuerDatenbestandUndKleinereNummerBeginnenVonVorn() {
        server.rueckmeldungen += listOf(meldung(8, 1), meldung(9, 2))
        u.laufe()
        server.rueckmeldungen.clear()
        server.rueckmeldungen += meldung(3, 3)
        u.laufe()
        assertEquals("letzte Nummer kleiner als since", listOf(3L), eintraege().map { it.nummer })
        server.datenbestand = "00000000-0000-4000-8000-0000000000d2"
        server.rueckmeldungen.clear()
        server.rueckmeldungen += listOf(meldung(5, 4))
        u.laufe()
        assertEquals(listOf(5L), eintraege().map { it.nummer })
    }

    @Test
    fun verkaufWirdZumOfflineLesenAbgelegt() {
        server.listen = """{"stand":"2023-11-14T22:13:20Z","listen":[{"liste":1,"weg":"verkaufen","eintraege":[
            {"isbn":"9783000000010","exemplar":"00000000-0000-4000-8000-0000000000b1","titel":null,
             "standort":{"kasten":"K03"},"paket":null}]}]}"""
        u.laufe()
        server.netzAus = true
        u.laufe()
        assertNotNull(lies("listen"))
        assertTrue(lies("listen")!!.contains("9783000000010"))
        assertNotNull(lies("besondere"))
        assertNotNull(lies("vorschlaege"))
    }

    @Test
    fun angenommeneEingabenBleibenSichtbarBisDerStandNeuerIst() {
        runBlocking { u.speicher.gib(Eingabe.StatusGeaendert("00000000-0000-4000-8000-0000000000b1", "entnommen")) }
        u.laufe()
        u.laufe()
        assertEquals(1, runBlocking { u.zugriff.ereignisse() }.size)
        server.jetzt += 60_000
        server.stand = server.jetzt
        u.laufe()
        assertEquals(0, runBlocking { u.zugriff.ereignisse() }.size)
    }

    @Test
    fun ohneLaufDerPipelineGibtEsNochNichtsZuLoeschen() {
        server.stand = null
        runBlocking { u.speicher.gib(Eingabe.StatusGeaendert("00000000-0000-4000-8000-0000000000b1", "entnommen")) }
        u.laufe()
        u.laufe()
        assertEquals(1, runBlocking { u.zugriff.ereignisse() }.size)
        assertNull(runBlocking { u.zugriff.ereignisse() }.single().grund)
    }

    /** Der Posteingang ist ohne Netz lesbar, also liegen auch die Rückenbilder am Handy. */
    @Test
    fun rueckenbilderKommenBeimAbgleichAufsHandy() {
        val inhalt = "erfundener Buchruecken".toByteArray()
        val da = Dateien.sha256(inhalt)
        val fehlt = "f".repeat(64)
        server.bilder[da] = inhalt
        server.rueckmeldungen += listOf(buch(1, 1, da), buch(2, 2, fehlt))
        assertEquals("ein fehlendes Bild hält nichts auf", Ergebnis.FERTIG, u.laufe().ergebnis)
        assertArrayEquals(inhalt, u.dateien.vomServer(da, "klein").readBytes())
        server.anfragen.clear()
        u.laufe()
        assertEquals("Vorhandenes wird nicht neu geholt", 0, server.anfragen.count { it == "GET /v1/images/$da" })
    }

    private fun buch(nummer: Long, stelle: Int, bild: String): JsonObject {
        val kennung = "00000000-0000-4000-8000-%012d".format(stelle)
        val daten = """{"exemplar":"$kennung","aufnahme":null,"standort":{"kasten":"K03"},"erkennung":"sicher",
            "bestaetigt":false,"autor":null,"titel":null,"verlag":null,"sprache":null,"schrift":null,"ausgabe":null,
            "vorschlaege":[],"vorgemerkt":false,"ruecken_bild":"$bild"}"""
        return JsonObject(
            mapOf(
                "nummer" to JsonPrimitive(nummer),
                "zeitpunkt" to JsonPrimitive(Zeit.text(1_700_000_000_000)),
                "art" to JsonPrimitive("buch"),
                "kennung" to JsonPrimitive(kennung),
                "geloescht" to JsonPrimitive(false),
                "daten" to Json.parseToJsonElement(daten),
            ),
        )
    }

    private fun beispielAenderungen() = Json.parseToJsonElement(Vertrag.beispiel("api/Aenderungen.json"))
        .jsonObject.getValue("eintraege").jsonArray.map { it.jsonObject }

    private fun stand() = runBlocking { beobachte(u.db).first() }

    /** T7: Was /v1/changes liefert, steht danach in der Sicht; Gelöschtes verschwindet. */
    @Test
    fun aenderungenDesBestandsWerdenUebernommen() {
        server.aenderungen += beispielAenderungen()
        u.laufe()
        val buch = stand().buecher.values.single()
        assertEquals("00000000-0000-4000-8000-000000000021", buch.exemplar)
        assertEquals("Die Gezeiten der Papierstadt", buch.titel)
        assertEquals("Verlag Nirgendwo", buch.verlag)
        assertEquals("9780000000002", buch.isbn)
        assertEquals("B2", buch.standort.boden)

        val weg = server.aenderungen.first { it.getValue("kennung").jsonPrimitive.content == buch.exemplar }
        server.aenderungen += JsonObject(
            weg + mapOf("nummer" to JsonPrimitive(4), "geloescht" to JsonPrimitive(true), "daten" to JsonNull),
        )
        u.laufe()
        assertEquals(0, stand().buecher.size)
    }

    /** T8: Ein neuer Datenbestand leert auch Änderungen und Listen, selbst wenn die neuen Listen ausbleiben. */
    @Test
    fun neuerDatenbestandLeertAuchAenderungenUndListen() {
        server.aenderungen += beispielAenderungen()
        server.listen = """{"stand":"2023-11-14T22:13:20Z","listen":[{"liste":1,"weg":"verkaufen","eintraege":[
            {"isbn":"9780000000002","exemplar":"00000000-0000-4000-8000-000000000021","titel":null,
            "standort":{"kasten":"K03"},"paket":null}]}]}"""
        u.laufe()
        assertEquals(1, stand().listen.size)
        server.aenderungen.clear()
        server.datenbestand = "00000000-0000-4000-8000-0000000000d2"
        server.stoerung = { if (it.contains("verkauf")) NachgestellterServer.Stoerung.VERBINDUNG_WEG else null }
        u.laufe()
        assertEquals(0, runBlocking { u.zugriff.eintraege() }.size)
        assertEquals(0, stand().listen.size)
    }
}
