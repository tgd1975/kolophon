package io.github.tgd1975.kolophon.erfassung

import io.github.tgd1975.kolophon.api.Eingabe
import io.github.tgd1975.kolophon.api.Punkt
import io.github.tgd1975.kolophon.api.Standort
import io.github.tgd1975.kolophon.api.Zeit
import io.github.tgd1975.kolophon.erfassung.ui.Stand
import io.github.tgd1975.kolophon.erfassung.ui.beobachte
import kotlinx.coroutines.flow.first
import kotlinx.coroutines.runBlocking
import kotlinx.serialization.json.JsonNull
import io.github.tgd1975.kolophon.erfassung.daten.AblageZeile
import io.github.tgd1975.kolophon.erfassung.abgleich.Ablage
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.jsonObject
import kotlinx.serialization.json.jsonPrimitive
import org.junit.After
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.RobolectricTestRunner

private fun id(n: Int) = "00000000-0000-4000-8000-%012d".format(n)

/** contracts/README.md, „Besondere Bücher und Sperre": ein gesperrtes Buch ist in keinem Paket. */
@RunWith(RobolectricTestRunner::class)
class PaketTest {
    private val u = Umgebung()
    private val server = u.server

    @After fun ende() = u.ende()

    private fun gib(e: Eingabe) = runBlocking { u.speicher.gib(e) }

    private fun stand(): Stand = runBlocking { beobachte(u.db).first() }

    private fun buch(n: Int, aufnahme: String? = null, kasten: String = "K03"): JsonObject {
        val daten = """{"exemplar":"${id(n)}","aufnahme":${aufnahme?.let { "\"$it\"" } ?: "null"},
            "standort":{"kasten":"$kasten"},"erkennung":"sicher","bestaetigt":false,"autor":null,"titel":null,
            "verlag":null,"sprache":null,"schrift":null,"ausgabe":null,"vorschlaege":[],"vorgemerkt":false,
            "ruecken_bild":null}"""
        return JsonObject(
            mapOf(
                "nummer" to JsonPrimitive(n), "zeitpunkt" to JsonPrimitive(Zeit.text(1_700_000_000_000)),
                "art" to JsonPrimitive("buch"), "kennung" to JsonPrimitive(id(n)),
                "geloescht" to JsonPrimitive(false), "daten" to Json.parseToJsonElement(daten),
            ),
        )
    }

    private fun inhalt() = stand().pakete.associate { p -> p.paket to p.buecher.map { it.exemplar } }

    private fun gesperrt() = stand().pakete.flatMap { p -> p.gesperrt.map { it.exemplar } }

    private fun inPaket(vararg n: Int) = n.forEach { gib(Eingabe.PaketZugeordnet(id(it), "P1")) }

    /** TN8: Der Stand zeigt die ISBN-Listen ohne das, was eine eigene Eingabe herausnimmt. */
    @Test
    fun eigeneEingabenNehmenBuecherAusDenListenDesStands() {
        val eintraege = (1..3).joinToString(",") {
            """{"exemplar":"${id(it)}","isbn":"9783000000010","titel":null,"standort":{"kasten":"K03"},"paket":null}"""
        }
        server.listen = """{"stand":null,"listen":[{"liste":1,"weg":"verkaufen","eintraege":[$eintraege]}]}"""
        u.laufe()
        fun inListe() = stand().listen.flatMap { l -> l.eintraege.map { it.exemplar } }
        assertEquals(listOf(id(1), id(2), id(3)), inListe())
        gib(Eingabe.Vorgemerkt(exemplar = id(1)))
        gib(Eingabe.AngabeKorrigiert(id(2), "isbn", JsonNull))
        assertEquals(listOf(id(3)), inListe())
    }

    /** TN9: Auch eine ganze Antwort, die sich nicht lesen lässt, wird gemeldet. */
    @Test
    fun unlesbareAntwortZaehltImStand() {
        runBlocking { u.zugriff.schreibe(AblageZeile(Ablage.LISTEN, "{halb")) }
        assertEquals(1, stand().unlesbar)
    }

    @Test
    fun vorgemerktesStehtNichtMehrImPaketUndWirdZumHerausnehmenGenannt() {
        server.rueckmeldungen += listOf(buch(1), buch(2))
        u.laufe()
        inPaket(1, 2)
        gib(Eingabe.Vorgemerkt(exemplar = id(1)))
        assertEquals(mapOf("P1" to listOf(id(2))), inhalt())
        assertEquals(listOf(id(1)), gesperrt())
    }

    /**
     * Buch 2 trägt nicht die Kennung des Fotos, steht aber in dessen Kasten K03: Ein neues Foto kann es
     * zeigen, ohne dass das Handy es weiß. Buch 3 steht anderswo.
     */
    @Test
    fun vormerkungImFotoSperrtAlleBuecherDesFotosUndSeinesKastens() {
        val aufnahme = u.aufnahme()
        server.rueckmeldungen += listOf(buch(1, aufnahme), buch(2), buch(3, kasten = "K04"))
        u.laufe()
        inPaket(1, 2, 3)
        gib(Eingabe.Vorgemerkt(bild = stand().bilderVon(aufnahme).single().id))
        assertTrue(stand().buecher.getValue(id(1)).vorgemerkt)
        assertEquals(mapOf("P1" to listOf(id(3))), inhalt())
        assertEquals(listOf(id(1), id(2)), gesperrt())
    }

    /** Auch wenn das Buch inzwischen woanders steht. */
    @Test
    fun vormerkungImFotoTrifftDieBuecherDerAufnahmeImmer() {
        val aufnahme = u.aufnahme()
        server.rueckmeldungen += buch(1, aufnahme, kasten = "K04")
        u.laufe()
        inPaket(1)
        gib(Eingabe.Vorgemerkt(bild = stand().bilderVon(aufnahme).single().id))
        assertEquals(listOf(id(1)), gesperrt())
    }

    @Test
    fun abgegebenEntnommenUndZurueckgehaltenZaehlenNicht() {
        server.rueckmeldungen += (1..5).map { buch(it) }
        u.laufe()
        inPaket(1, 2, 3, 4, 5)
        gib(Eingabe.StatusGeaendert(id(1), "abgegeben"))
        gib(Eingabe.StatusGeaendert(id(2), "entnommen"))
        gib(Eingabe.StatusGeaendert(id(3), "zurueckgehalten"))
        gib(Eingabe.StatusGeaendert(id(4), "verkaufen"))
        assertEquals(mapOf("P1" to listOf(id(4), id(5))), inhalt())
    }

    /** Auch wenn der Stand vom Server kommt und keine eigene Eingabe mehr offen ist. */
    @Test
    fun abgegebenesVomServerZaehltNicht() {
        server.aenderungen += listOf(exemplar(1, "abgegeben"), exemplar(2, "verkaufen"))
        u.laufe()
        assertEquals(mapOf("P1" to listOf(id(2))), inhalt())
    }

    private fun exemplar(n: Int, status: String): JsonObject {
        val daten = """{"exemplar":"${id(n)}","ausgabe":null,"aufnahme":null,"standort":{"kasten":"K03"},
            "status":"$status","erkennung":"sicher","bestaetigt":false,
            "gelesen":{"autor":null,"titel":null,"verlag":null,"sprache":null},"zustand":null,"signiert":null,
            "widmung":null,"isbn_gescannt":null,"vorgemerkt":false,"entscheidung":null,"paket":"P1",
            "angenommen":null,"ruecken_bild":null}"""
        return JsonObject(
            mapOf(
                "nummer" to JsonPrimitive(n), "zeitpunkt" to JsonPrimitive(Zeit.text(1_700_000_000_000)),
                "art" to JsonPrimitive("exemplar"), "kennung" to JsonPrimitive(id(n)),
                "geloescht" to JsonPrimitive(false), "daten" to Json.parseToJsonElement(daten),
            ),
        )
    }

    @Test
    fun ausDemPaketNehmenGehtAuchBeiGesperrtenBuechern() {
        server.rueckmeldungen += buch(1)
        u.laufe()
        inPaket(1)
        gib(Eingabe.Vorgemerkt(exemplar = id(1)))
        u.uhr.vergehe(1_000)
        gib(Eingabe.PaketZugeordnet(id(1), null))
        assertEquals(emptyList<String>(), gesperrt())
        assertEquals(emptyMap<String, List<String>>(), inhalt())
    }

    /** T10: Die Vormerkung im Foto nimmt die Bücher sofort aus Listen und Vorschlägen und geht mit Bild hinaus. */
    @Test
    fun vormerkungImFotoFiltertListenUndVorschlaege() {
        val aufnahme = u.aufnahme()
        server.rueckmeldungen += buch(1, aufnahme)
        server.listen = """{"stand":"2023-11-14T22:13:20Z","listen":[{"liste":1,"weg":"verkaufen","eintraege":[
            {"isbn":"9783000000010","exemplar":"${id(1)}","titel":null,"standort":{"kasten":"K03"},"paket":null}]}]}"""
        server.vorschlaege = """{"stand":"2023-11-14T22:13:20Z","eintraege":[{"exemplar":"${id(1)}",
            "standort":{"kasten":"K03"},"titel":null,"autoren":[],"ruecken_bild":null,"weg":"verkaufen",
            "hinweis":"scannen","begruendung":"Erfunden","zurueckgehalten":false,"isbn":"9783000000010",
            "isbn_aus_scan":false,"status":"verkaufen"}],"weiter":null}"""
        u.laufe()
        assertEquals(1, stand().listen.size)
        assertEquals(1, stand().vorschlaege.size)
        val bild = stand().bilderVon(aufnahme).single().id
        gib(Eingabe.Vorgemerkt(bild = bild, punkt = Punkt(0.25, 0.5)))
        assertEquals(0, stand().listen.size)
        assertEquals(0, stand().vorschlaege.size)
        u.laufe()
        val daten = server.ereignisse.values.single().getValue("daten").jsonObject
        assertEquals(bild, daten.getValue("bild").jsonPrimitive.content)
    }

    /** Zwei Bücher im Paket und zu Buch 1 ein Nachfoto mit so vielen Bildern. */
    private fun nachfoto(bilder: Int = 1, abschliessen: Boolean = true): String {
        server.rueckmeldungen += listOf(buch(1), buch(2))
        u.laufe()
        inPaket(1, 2)
        return runBlocking {
            val aufnahme = u.speicher.beginne("buch", Standort("K03"), exemplar = id(1))
            repeat(bilder) { u.speicher.fuegeHinzu(aufnahme, u.bild(), "vorderseite".takeIf { _ -> it == 0 }) }
            if (abschliessen) u.speicher.schliesse(aufnahme)
            aufnahme
        }
    }

    private fun meldet(nummer: Int, aufnahme: String, bild: Int, stand: String) {
        val kennung = stand().bilderVon(aufnahme)[bild].id
        server.rueckmeldungen += JsonObject(
            mapOf(
                "nummer" to JsonPrimitive(nummer), "zeitpunkt" to JsonPrimitive(Zeit.text(1_700_000_000_000)),
                "art" to JsonPrimitive("foto"), "kennung" to JsonPrimitive(kennung),
                "geloescht" to JsonPrimitive(false),
                "daten" to Json.parseToJsonElement(
                    """{"aufnahme":"$aufnahme","bild":"$kennung","stand":"$stand","buecher":null,"meldung":null}""",
                ),
            ),
        )
        u.laufe()
    }

    /** Am Handy liegen beide Bücher in einer ISBN-Liste und bei den Vorschlägen. */
    private fun verkaufsstandVomServer() {
        val liste = (1..2).joinToString(",") {
            """{"exemplar":"${id(it)}","isbn":"9783000000010","titel":null,"standort":{"kasten":"K03"},"paket":null}"""
        }
        server.listen = """{"stand":null,"listen":[{"liste":1,"weg":"verkaufen","eintraege":[$liste]}]}"""
        val vorschlaege = (1..2).joinToString(",") {
            """{"exemplar":"${id(it)}","standort":{"kasten":"K03"},"titel":null,"autoren":[],"ruecken_bild":null,
            "weg":"verkaufen","hinweis":null,"begruendung":"Erfunden","zurueckgehalten":false,"isbn":null,
            "isbn_aus_scan":false,"status":"verkaufen"}"""
        }
        server.vorschlaege = """{"stand":null,"eintraege":[$vorschlaege],"weiter":null}"""
    }

    private fun inListen() = stand().listen.flatMap { l -> l.eintraege.map { it.exemplar } }

    private fun vorgeschlagen() = stand().vorschlaege.map { it.exemplar }

    private fun inListenUndVorschlaegen(vararg n: Int) {
        assertEquals(n.map(::id), inListen())
        assertEquals(n.map(::id), vorgeschlagen())
    }

    /** G12: Dieselbe Regel für die am Handy gespeicherten ISBN-Listen und Vorschläge. */
    @Test
    fun nachfotoNimmtDasBuchAuchAusListenUndVorschlaegenBisEsVerarbeitetIst() {
        verkaufsstandVomServer()
        val aufnahme = nachfoto()
        inListenUndVorschlaegen(2)
        u.laufe()
        inListenUndVorschlaegen(2)
        meldet(3, aufnahme, 0, "verarbeitet")
        inListenUndVorschlaegen(1, 2)
    }

    @Test
    fun einGescheitertesNachfotoVerstecktNichtsAusListenUndVorschlaegen() {
        verkaufsstandVomServer()
        val aufnahme = nachfoto()
        u.laufe()
        meldet(3, aufnahme, 0, "fehlgeschlagen")
        inListenUndVorschlaegen(1, 2)
    }

    private val beide = mapOf("P1" to listOf(id(1), id(2)))
    private val ohneEins = mapOf("P1" to listOf(id(2)))

    /** G12: Ein Nachfoto nimmt das Buch sofort aus den Paketen, bis der Server es verarbeitet hat. */
    @Test
    fun nachfotoNimmtDasBuchAusDemPaketBisEsVerarbeitetIst() {
        val aufnahme = nachfoto()
        assertEquals(ohneEins, inhalt())
        u.laufe()
        assertTrue(stand().aufnahmen.single().fertig)
        assertEquals(ohneEins, inhalt())
        meldet(3, aufnahme, 0, "wartet")
        assertEquals(ohneEins, inhalt())
        meldet(4, aufnahme, 0, "verarbeitet")
        assertEquals(beide, inhalt())
        // Es ist nicht vorgemerkt und steht nicht zum Herausnehmen.
        assertEquals(emptyList<String>(), gesperrt())
    }

    @Test
    fun erstWennAlleBilderDesNachfotosGemeldetSindIstEsVerarbeitet() {
        val aufnahme = nachfoto(bilder = 2)
        u.laufe()
        meldet(3, aufnahme, 0, "verarbeitet")
        assertEquals(ohneEins, inhalt())
        meldet(4, aufnahme, 1, "verarbeitet")
        assertEquals(beide, inhalt())
    }

    @Test
    fun einGescheitertesNachfotoVerstecktDasBuchNicht() {
        val aufnahme = nachfoto()
        u.laufe()
        meldet(3, aufnahme, 0, "fehlgeschlagen")
        assertEquals(beide, inhalt())
    }

    /** Was der Server nie nimmt, wartet auf den Menschen und versteckt nichts. */
    @Test
    fun einVomServerAbgelehntesNachfotoVerstecktDasBuchNicht() {
        val aufnahme = nachfoto()
        runBlocking {
            val zeile = u.zugriff.aufnahme(aufnahme)!!
            u.zugriff.aendere(zeile.copy(endgueltig = true, grund = "zu_gross"))
        }
        assertEquals(beide, inhalt())
    }

    @Test
    fun einOffenesNachfotoVerstecktDasBuchNochNicht() {
        nachfoto(abschliessen = false)
        assertEquals(beide, inhalt())
    }

    private fun markiere(aufnahme: String, bild: Int = 0) =
        gib(Eingabe.Vorgemerkt(bild = stand().bilderVon(aufnahme)[bild].id, punkt = Punkt(0.5, 0.5)))

    /** contracts/README.md: Ein im eigenen Nachfoto vorgemerktes Buch fehlt ab dem Vormerken. */
    @Test
    fun imOffenenNachfotoVorgemerktesFehltSofortUndKommtNachDemVerwerfenWieder() {
        verkaufsstandVomServer()
        val aufnahme = nachfoto(abschliessen = false)
        markiere(aufnahme)
        assertEquals(ohneEins, inhalt())
        inListenUndVorschlaegen(2)
        runBlocking { u.speicher.verwerfe(aufnahme) }
        assertEquals(beide, inhalt())
        inListenUndVorschlaegen(1, 2)
    }

    @Test
    fun imAbgelehntenNachfotoVorgemerktesBleibtAusgeblendetBisDasFotoVerworfenIst() {
        verkaufsstandVomServer()
        val aufnahme = nachfoto()
        markiere(aufnahme)
        runBlocking {
            val zeile = u.zugriff.aufnahme(aufnahme)!!
            u.zugriff.aendere(zeile.copy(endgueltig = true, grund = "zu_gross"))
        }
        assertEquals(ohneEins, inhalt())
        inListenUndVorschlaegen(2)
        runBlocking { u.speicher.verwerfe(aufnahme) }
        assertEquals(beide, inhalt())
        inListenUndVorschlaegen(1, 2)
    }

    /** Nach einem Nachfoto sind die Listen am Handy alt: Der nächste Lauf holt sie neu. */
    @Test
    fun nachEinemGesendetenNachfotoWirdDieVerkaufslisteNeuGeholt() {
        verkaufsstandVomServer()
        val aufnahme = nachfoto(abschliessen = false)
        u.laufe()
        inListenUndVorschlaegen(1, 2)
        server.listen = """{"stand":null,"listen":[]}"""
        server.vorschlaege = """{"stand":null,"eintraege":[],"weiter":null}"""
        runBlocking { u.speicher.schliesse(aufnahme) }
        u.laufe()
        meldet(3, aufnahme, 0, "verarbeitet")
        inListenUndVorschlaegen()
    }
}
