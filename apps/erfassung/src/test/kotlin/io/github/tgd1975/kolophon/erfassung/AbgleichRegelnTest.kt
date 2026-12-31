package io.github.tgd1975.kolophon.erfassung

import io.github.tgd1975.kolophon.api.Eingabe
import io.github.tgd1975.kolophon.erfassung.NachgestellterServer.Stoerung
import io.github.tgd1975.kolophon.erfassung.abgleich.Abgleich
import io.github.tgd1975.kolophon.erfassung.abgleich.Ablage
import io.github.tgd1975.kolophon.erfassung.abgleich.Ergebnis
import io.github.tgd1975.kolophon.erfassung.abgleich.Schwellen
import io.github.tgd1975.kolophon.erfassung.daten.AblageZeile
import io.github.tgd1975.kolophon.erfassung.daten.Zeitstempel
import io.github.tgd1975.kolophon.erfassung.daten.Zustand
import io.github.tgd1975.kolophon.erfassung.ui.beobachte
import kotlinx.coroutines.flow.first
import kotlinx.coroutines.runBlocking
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonObject
import okhttp3.mockwebserver.MockResponse
import org.junit.After
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.RobolectricTestRunner

private fun id(n: Int) = "00000000-0000-4000-8000-%012d".format(n)

@RunWith(RobolectricTestRunner::class)
class AbgleichRegelnTest {
    private val u = Umgebung()
    private val server = u.server

    @After fun ende() = u.ende()

    private fun gib(e: Eingabe) = runBlocking { u.speicher.gib(e) }

    private fun ereignisse() = runBlocking { u.zugriff.ereignisse() }

    private fun aufnahmen() = runBlocking { u.zugriff.aufnahmen() }

    private fun stand() = runBlocking { beobachte(u.db).first() }

    private fun aufrufe(teil: String) = server.anfragen.count { teil in it }

    /**
     * contracts/README.md, „Stand": info.stand ist der Beginn des letzten Laufs mit Änderungen.
     * Der Date-Kopf kennt nur ganze Sekunden.
     */
    @Test
    fun vergessenWirdErstNachEinemLaufDerNachDerAnnahmeBegann() {
        gib(Eingabe.Vorgemerkt(exemplar = id(1)))
        for (stand in listOf(server.jetzt - 1_000, server.jetzt, server.jetzt + 500)) {
            server.stand = stand
            u.laufe()
            u.laufe()
            assertEquals("$stand", 1, ereignisse().size)
        }
        server.stand = server.jetzt + 1_000
        u.laufe()
        assertEquals(0, ereignisse().size)
    }

    /** A6: Die Antwort auf den Abschluss ging verloren, und inzwischen hat sich der Abschluss geändert. */
    @Test
    fun konfliktBeimAbschlussEinerSchonAbgeschlossenenAufnahmeIstFertig() {
        val aufnahme = u.aufnahme()
        server.stoerung = { if (it.endsWith("/abschluss")) Stoerung.ANTWORT_VERLOREN else null }
        u.laufe()
        server.stoerung = { null }
        runBlocking {
            val zeile = u.zugriff.aufnahme(aufnahme)!!
            u.zugriff.aendere(zeile.copy(abgeschlossen = Zeitstempel(zeile.abgeschlossen!!.wand - 7_000, 0, 1)))
        }
        u.laufe()
        val zeile = aufnahmen().single()
        assertTrue("fertig, nicht ${zeile.grund}", zeile.fertig)
        assertEquals(false, zeile.endgueltig)
    }

    /** A9: Jeder Schritt hängt an seiner Fähigkeit. */
    @Test
    fun ohneFaehigkeitKeinAufruf() {
        u.aufnahme()
        gib(Eingabe.Vorgemerkt(exemplar = id(1)))
        server.faehigkeiten = emptyList()
        assertEquals(Ergebnis.FERTIG, u.laufe().ergebnis)
        assertEquals(listOf("GET /v1/info"), server.anfragen)
        assertEquals("nichts geht verloren", 1, ereignisse().count { it.zustand == Zustand.WARTET })
        assertEquals(1, aufnahmen().count { !it.fertig && !it.endgueltig })
    }

    /** A10: Verkaufsdaten nur, wenn sich etwas getan haben kann. */
    @Test
    fun verkaufsdatenNurBeiNeuemStandEigenenEingabenOderNachEinigenMinuten() {
        fun geholt(): Int {
            server.anfragen.clear()
            u.laufe()
            return aufrufe("/v1/verkauf/listen")
        }
        assertEquals("beim ersten Mal", 1, geholt())
        assertEquals("unverändert", 0, geholt())
        server.stand = server.stand!! + 1_000
        assertEquals("neuer Stand", 1, geholt())
        server.datenbestand = "00000000-0000-4000-8000-0000000000d2"
        assertEquals("neuer Datenbestand", 1, geholt())
        gib(Eingabe.Vorgemerkt(exemplar = id(1)))
        assertEquals("eigene Eingabe", 1, geholt())
        u.uhr.vergehe(6 * 60_000L)
        server.jetzt += 6 * 60_000L
        assertEquals("einige Minuten", 1, geholt())
    }

    /**
     * P16: Lehnt der Server die Eingaben als Ganzes ab, gehen Fotos und Rückmeldungen trotzdem.
     * Regel aus contracts/README.md, „Ereignisse".
     */
    @Test
    fun abgelehnterStapelHaeltFotosUndRueckmeldungenNichtAuf() {
        val aufnahme = u.aufnahme()
        gib(Eingabe.Vorgemerkt(exemplar = id(1)))
        server.stoerung = { if (it == "POST /v1/events") server.fehler(422, "anfrage_ungueltig") else null }
        val lauf = u.laufe()
        assertEquals("anfrage_ungueltig", lauf.ursache)
        assertEquals(setOf(aufnahme), server.aufnahmen.keys)
        assertTrue(aufnahmen().single().fertig)
        assertEquals("die Eingabe bleibt", Zustand.WARTET, ereignisse().single().zustand)
    }

    /** T5: Ein einzelnes zu großes Ereignis hält die anderen nicht auf. */
    @Test
    fun einZuGrossesEreignisHaeltDieAnderenNichtAuf() {
        gib(Eingabe.Vorgemerkt(exemplar = id(1), grund = "x".repeat(400)))
        gib(Eingabe.Vorgemerkt(exemplar = id(2)))
        server.jsonBytes = 500
        u.laufe()
        assertEquals(listOf(id(2)), server.ereignisse.values.map { it.toString().substringAfter("\"exemplar\":\"").take(36) })
        assertEquals(listOf("zu_gross"), ereignisse().filter { it.zustand == Zustand.WARTET }.map { it.grund })
    }

    /** N3: Hinter drei Abgewiesenen kommt die Vormerkung trotzdem im selben Lauf an. */
    @Test
    fun abgewieseneEingabenHaltenSpaetereNichtAuf() {
        repeat(3) { gib(Eingabe.Vorgemerkt(exemplar = id(1 + it), grund = "x".repeat(400))) }
        gib(Eingabe.Vorgemerkt(exemplar = id(9)))
        server.jsonBytes = 500
        u.laufe()
        assertEquals(1, server.ereignisse.size)
        assertEquals(3, ereignisse().count { it.zustand == Zustand.WARTET })
    }

    /** N3: Unter den Abgewiesenen kommt jede wieder an die Reihe. */
    @Test
    fun jedeAbgewieseneWirdWiederVersucht() {
        repeat(3) { gib(Eingabe.Vorgemerkt(exemplar = id(1 + it), grund = "x".repeat(500))) }
        gib(Eingabe.Vorgemerkt(exemplar = id(4), grund = "x".repeat(200)))
        server.jsonBytes = 400
        u.laufe()
        // Jetzt passt die vierte durch die Grenze, die drei großen nicht.
        server.jsonBytes = 620
        repeat(2) { u.laufe() }
        assertTrue(server.ereignisse.values.any { id(4) in it.toString() })
    }

    /** SN2: Was am Handy nicht mehr lesbar wäre, wird nicht gespeichert und zählt als unlesbar. */
    @Test
    fun zuGrosseUndZuTiefeEintraegeWerdenNichtGespeichert() {
        fun eintrag(n: Int, daten: String) = Json.parseToJsonElement(
            """{"nummer":$n,"art":"buch","kennung":"${id(n)}","zeitpunkt":"2027-01-01T00:00:00Z",
            "geloescht":false,"daten":$daten}""",
        ) as JsonObject
        server.rueckmeldungen += eintrag(1, """{"titel":"${"x".repeat(5_000)}"}""")
        server.rueckmeldungen += eintrag(2, """{"a":""" + "[".repeat(40) + "]".repeat(40) + "}")
        // Ein Server, der sich nicht an den Vertrag hält: an der Schemaprüfung vorbei.
        val seite = """{"eintraege":${server.rueckmeldungen},"naechste":2,"weitere":false}"""
        server.stoerung = {
            if (it == "GET /v1/results") {
                MockResponse().setHeader("Content-Type", "application/json").setBody(seite)
            } else {
                null
            }
        }
        val abgleich = Abgleich(
            u.db, u.dateien, u.klient(), u.uhr, "probe-a", Schwellen(eintragBytes = 2_000, eintragTiefe = 16),
        )
        runBlocking { abgleich.laufe() }
        val gespeichert = runBlocking { u.zugriff.eintraege() }
        assertEquals(2, gespeichert.size)
        assertTrue(gespeichert.all { it.daten.length < 100 })
        assertEquals(2, stand().unlesbar)
    }

    /** TN4: Geht die Uhr weit neben der des Servers, steht das im Stand. */
    @Test
    fun abweichendeUhrStehtImStand() {
        u.uhr.vorlauf = 3_600_000
        u.laufe()
        assertTrue(stand().uhrAbweichung!! > 3_000_000)
        u.uhr.vorlauf = 0
        u.laufe()
        assertEquals(null, stand().uhrAbweichung)
    }

    /** T6: Uhr 1 h vor, abgelehnt; später angenommen, Antwort verloren; dann wird die Uhr richtig gestellt. */
    @Test
    fun verloreneAntwortUndDannRichtigeUhrIstKeineAblehnung() {
        u.uhr.vorlauf = 3_600_000
        gib(Eingabe.Vorgemerkt(exemplar = id(1)))
        u.laufe()
        assertEquals("zeit_falsch", ereignisse().single().grund)
        u.uhr.vergehe(56 * 60_000L)
        server.jetzt += 56 * 60_000L
        var einmal = true
        server.stoerung = {
            if (it == "POST /v1/events" && einmal) Stoerung.ANTWORT_VERLOREN.also { einmal = false } else null
        }
        u.laufe()
        assertEquals(1, server.ereignisse.size)
        u.uhr.vorlauf = 0
        u.laufe()
        assertEquals(emptyList<String>(), ereignisse().filter { it.zustand == Zustand.ABGELEHNT }.map { it.grund })
        assertEquals(1, server.ereignisse.size)
    }

    /** A8: Ein endgültig abgelehntes Foto lässt sich weglassen, der Rest wird abgeschlossen. */
    @Test
    fun ohneDasAbgelehnteFotoWirdDerRestAbgeschlossen() {
        val aufnahme = u.aufnahme(bilder = 3, art = "kasten")
        val zweites = runBlocking { u.zugriff.bilder(aufnahme) }[1]
        server.stoerung = {
            if (it.endsWith("/bilder/${zweites.id}")) server.fehler(415, "typ_nicht_unterstuetzt") else null
        }
        u.laufe()
        assertEquals(mapOf(aufnahme to zweites.id), stand().abgelehnteBilder)
        runBlocking { u.speicher.lasseWeg(aufnahme) }
        u.laufe()
        assertTrue(aufnahmen().single().fertig)
        assertEquals(2, server.aufnahmen.getValue(aufnahme).bilder.size)
        assertEquals(emptyMap<String, String>(), stand().abgelehnteBilder)
    }

    /** A11: Mehr als die Obergrenze wird gekürzt und gesagt. */
    @Test
    fun gekuerzteVorschlaegeSindAlsSolcheErkennbar() {
        val eintrag = """{"exemplar":"${id(1)}","standort":{"kasten":"K03"},"titel":null,"autoren":[],
            "ruecken_bild":null,"weg":null,"hinweis":null,"begruendung":null,"zurueckgehalten":false,"isbn":null,
            "isbn_aus_scan":false,"status":"offen"}"""
        server.vorschlaege = """{"stand":null,"eintraege":[$eintrag],"weiter":"seite2"}"""
        val abgleich = Abgleich(u.db, u.dateien, u.klient(), u.uhr, "probe-a", Schwellen(vorschlaegeHoechstens = 1))
        runBlocking { abgleich.laufe() }
        assertTrue(stand().vorschlaegeGekuerzt)
    }

    /** R1: Was der Server an Text schickt, darf keine Zeile der Datenbank sprengen. */
    @Test
    fun ueberlangeTexteDesServersWerdenGekuerztGespeichert() {
        val lang = "x".repeat(600_000)
        val aufnahme = u.aufnahme()
        gib(Eingabe.Vorgemerkt(exemplar = id(1)))
        gib(Eingabe.Vorgemerkt(exemplar = id(2)))
        fun antwort(status: Int, koerper: String) =
            MockResponse().setResponseCode(status).setHeader("Content-Type", "application/json").setBody(koerper)
        val ergebnisse = ereignisse().mapIndexed { i, e ->
            val grund = if (i == 0) lang else "schema"
            """{"stelle":$i,"kennung":"${e.kennung}","ergebnis":"abgelehnt","grund":"$grund","meldung":"$lang"}"""
        }
        val info = """{"backend":"lokal","version":"$lang","api":"v1","mindestversion_app":"0.1.0",
            "faehigkeiten":["events","captures"],
            "sammlung":{"kennung":"probe-a","name":"Probesammlung","zweck":"aufloesen"},"stand":null,
            "datenbestand":"$lang","letzte_aenderung":0,"letzte_rueckmeldung":0,
            "grenzen":{"bild_bytes":5000000,"bild_pixel":16000000,"bilder_je_aufnahme":200,"json_bytes":1000000}}"""
        server.stoerung = {
            when (it) {
                "GET /v1/info" -> antwort(200, info)
                "POST /v1/events" -> antwort(200, """{"ergebnisse":[${ergebnisse.joinToString(",")}]}""")
                "POST /v1/captures" -> antwort(400, """{"fehler":{"code":"$lang","meldung":"$lang","details":null}}""")
                else -> null
            }
        }
        u.laufe()
        ereignisse().forEach {
            assertTrue("grund ${it.grund!!.length}", it.grund!!.length <= 200)
            assertEquals(500, it.meldung!!.length)
        }
        assertTrue(aufnahmen().single { it.id == aufnahme }.grund!!.length <= 200)
        assertTrue(runBlocking { u.zugriff.lies(Ablage.DATENBESTAND) }!!.length <= 200)
        assertTrue("in Teilen gespeichert", runBlocking { u.zugriff.lies(Ablage.INFO) }!!.length <= 250_000)
        assertEquals(600_000, stand().info!!.version.length)

        // Derselbe Datenbestand gilt beim nächsten Lauf nicht als neuer.
        runBlocking { u.zugriff.schreibe(AblageZeile(Ablage.LISTEN, "bleibt")) }
        u.laufe()
        assertEquals("bleibt", runBlocking { u.zugriff.lies(Ablage.LISTEN) })
    }

    /** R1: Auch wenn der Server den ganzen Stapel nicht nimmt. */
    @Test
    fun ueberlangeMeldungZuEinerAbgewiesenenEingabeWirdGekuerzt() {
        val lang = "x".repeat(600_000)
        gib(Eingabe.Vorgemerkt(exemplar = id(1)))
        server.stoerung = {
            if (it == "POST /v1/events") {
                MockResponse().setResponseCode(422)
                    .setBody("""{"fehler":{"code":"$lang","meldung":"$lang","details":null}}""")
            } else {
                null
            }
        }
        u.laufe()
        val e = ereignisse().single()
        assertEquals(200, e.grund!!.length)
        assertEquals(500, e.meldung!!.length)
    }
}
