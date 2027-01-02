package io.github.tgd1975.kolophon.erfassung

import io.github.tgd1975.kolophon.api.BesonderesBuch
import io.github.tgd1975.kolophon.api.Eingabe
import io.github.tgd1975.kolophon.api.IsbnListe
import io.github.tgd1975.kolophon.api.Kandidat
import io.github.tgd1975.kolophon.api.ListenEintrag
import io.github.tgd1975.kolophon.api.Standort
import io.github.tgd1975.kolophon.api.Werte
import io.github.tgd1975.kolophon.api.Wertgrund
import io.github.tgd1975.kolophon.api.Zeit
import io.github.tgd1975.kolophon.api.test.Vertrag
import io.github.tgd1975.kolophon.erfassung.daten.EintragZeile
import io.github.tgd1975.kolophon.erfassung.daten.EreignisZeile
import io.github.tgd1975.kolophon.erfassung.daten.Quelle
import io.github.tgd1975.kolophon.erfassung.daten.Zeitstempel
import io.github.tgd1975.kolophon.erfassung.daten.Zustand
import io.github.tgd1975.kolophon.erfassung.fach.Buch
import io.github.tgd1975.kolophon.erfassung.fach.Posteingang
import io.github.tgd1975.kolophon.erfassung.fach.Sicht
import io.github.tgd1975.kolophon.erfassung.fach.ausgabeZurFreigabe
import io.github.tgd1975.kolophon.erfassung.fach.gesperrteStatus
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.jsonArray
import kotlinx.serialization.json.jsonObject
import kotlinx.serialization.json.jsonPrimitive
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

private fun id(n: Int) = "00000000-0000-4000-8000-%012d".format(n)

private fun eingabe(n: Int, e: Eingabe, zeit: Long, zustand: String = Zustand.WARTET) = EreignisZeile(
    id(1000 + n), n.toLong(), id(900), "probe-a", e.art, e.daten().toString(), Zeitstempel(zeit, 0, 1), zustand,
)

private fun buchEintrag(n: Int, erkennung: String = "sicher", vorgemerkt: Boolean = false, kasten: String = "K03") =
    EintragZeile(
        Quelle.RUECKMELDUNG, "buch", id(n), n.toLong(), Zeit.text(1_000),
        """{"exemplar":"${id(n)}","aufnahme":"${id(500)}","standort":{"kasten":"$kasten","boden":"B2"},
        "erkennung":"$erkennung","bestaetigt":false,"autor":"Erfundene Autorin","titel":"Titel $n","verlag":null,
        "sprache":"de","schrift":"Latn","ausgabe":null,"vorschlaege":[{"ausgabe":"${id(700)}","quelle":"dnb",
        "katalognummer":null,"autoren":["Autor laut Katalog"],"titel":"Titel laut Katalog","verlag":"Verlag",
        "auflage":null,"erscheinungsjahr":1987,"isbn":"9783000000010","sprache":"de","begruendung":null}],
        "vorgemerkt":$vorgemerkt,"ruecken_bild":null}""",
        neu = true,
    )

class SichtTest {
    @Test
    fun dieJuengsteEingabeGewinntUndIstSofortSichtbar() {
        val eingaben = listOf(
            eingabe(2, Eingabe.AngabeKorrigiert(id(1), "titel", JsonPrimitive("Neuer Titel")), 3_000),
            eingabe(1, Eingabe.AusgabeBestaetigt(id(1), id(700)), 2_000),
        )
        val buch = Sicht.buecher(listOf(buchEintrag(1, "unsicher")), eingaben).getValue(id(1))
        assertEquals("Neuer Titel", buch.titel)
        assertEquals("Autor laut Katalog", buch.autor)
        assertEquals("9783000000010", buch.isbn)
        assertTrue(buch.bestaetigt && buch.ausstehend)
    }

    /** Regel aus contracts/README.md, „Besondere Bücher und Sperre". */
    @Test
    fun abgegebenesGehtNurZurueckAufDenAnfang() {
        val zurueck = eingabe(1, Eingabe.StatusGeaendert(id(1), "abgegeben"), 2_000)
        val buch = Sicht.buecher(listOf(buchEintrag(1)), listOf(zurueck)).getValue(id(1))
        assertEquals(Werte.STATUS - "offen", Werte.STATUS.filter { it in gesperrteStatus(buch, zumAufloesen = true) })
        assertEquals(Werte.STATUS - "vorhanden", Werte.STATUS.filter { it in gesperrteStatus(buch, zumAufloesen = false) })
    }

    @Test
    fun freigegebenIstDerBodenNurMitGeltenderFreigabe() {
        val frei = eingabe(1, Eingabe.Freigegeben("K03", "B2", listOf(Eingabe.Gesehen(id(1), null))), 2_000)
        assertTrue(Sicht.freigegeben(listOf(frei), "K03", "B2"))
        assertFalse(Sicht.freigegeben(listOf(frei), "K03", null))
        assertFalse(Sicht.freigegeben(listOf(frei), "K03", "B3"))
        assertFalse(Sicht.freigegeben(listOf(frei.copy(zustand = Zustand.ABGELEHNT)), "K03", "B2"))
    }

    @Test
    fun abgelehnteEingabenWirkenNicht() {
        val abgelehnt = eingabe(1, Eingabe.StatusGeaendert(id(1), "entnommen"), 2_000, Zustand.ABGELEHNT)
        val buch = Sicht.buecher(listOf(buchEintrag(1)), listOf(abgelehnt)).getValue(id(1))
        assertEquals(null, buch.status)
        assertFalse(buch.ausstehend)
    }

    @Test
    fun entscheidungUndJuengeresVormerken() {
        val entschieden = eingabe(1, Eingabe.EntscheidungBesonders(id(1), "doch_verkaufen", listOf("geld")), 2_000)
        // Die geladenen Gründe: Nur wenn die Entscheidung alle nennt, gibt sie das Buch frei.
        val gruende = listOf(
            BesonderesBuch(
                id(1), Standort("K03"), emptyList(), null, null,
                listOf(Wertgrund("geld", "Erfunden", "Erfunden", "regel", null)), null, null, null,
            ),
        )
        val frei = Sicht.buecher(
            listOf(buchEintrag(1, vorgemerkt = true)), listOf(entschieden), besondere = gruende,
        ).getValue(id(1))
        assertFalse(frei.vorgemerkt)
        val wieder = eingabe(2, Eingabe.Vorgemerkt(exemplar = id(1)), 3_000)
        val gesperrt = Sicht.buecher(listOf(buchEintrag(1)), listOf(entschieden, wieder)).getValue(id(1))
        assertTrue(gesperrt.vorgemerkt)
        assertEquals(null, gesperrt.entscheidung)
    }

    @Test
    fun beispieleDesVertragsErgebenBuecher() {
        fun zeilen(datei: String, quelle: String) =
            Json.parseToJsonElement(Vertrag.beispiel(datei)).jsonObject.getValue("eintraege").jsonArray
                .map { it.jsonObject }
                .filter { it.getValue("geloescht").jsonPrimitive.content == "false" }
                .map {
                    EintragZeile(
                        quelle, it.getValue("art").jsonPrimitive.content, it.getValue("kennung").jsonPrimitive.content,
                        it.getValue("nummer").jsonPrimitive.content.toLong(),
                        it.getValue("zeitpunkt").jsonPrimitive.content, it.getValue("daten").toString(), false,
                    )
                }
        val eintraege = zeilen("api/Rueckmeldungen.json", Quelle.RUECKMELDUNG) +
            zeilen("api/Aenderungen.json", Quelle.AENDERUNG)
        val buecher = Sicht.buecher(eintraege, emptyList())
        val buch = buecher.getValue("00000000-0000-4000-8000-000000000021")
        assertEquals("Die Gezeiten der Papierstadt", buch.titel)
        assertEquals("Aurelia Fantasius", buch.autor)
        assertEquals("9780000000002", buch.isbn)
        assertEquals(0, Sicht.unlesbare(eintraege))
        val eingang = Posteingang.aus(eintraege, buecher)
        assertEquals(listOf("B4"), eingang.luecken.single().luecken.map { it.boden })
        assertEquals(1, eingang.vormerkungen.size)
        assertEquals(1, eingang.boeden.size)
    }

    /** contracts/README.md, „Besondere Bücher und Sperre": Noch nicht verarbeitet. */
    @Test
    fun vorgemerktesVerschwindetSofortAusDenListen() {
        val buecher = Sicht.buecher(
            listOf(buchEintrag(1), buchEintrag(2), buchEintrag(3, vorgemerkt = true), buchEintrag(4)), emptyList(),
        )
        val eingaben = listOf(
            eingabe(1, Eingabe.Vorgemerkt(exemplar = id(1)), 2_000),
            eingabe(2, Eingabe.StatusGeaendert(id(2), "verkaufen"), 2_000),
            eingabe(3, Eingabe.AnkaufGemeldet(id(4), true), 2_000),
        )
        val ohne = Sicht.nichtImVerkauf(eingaben, emptyList(), buecher)
        assertEquals(setOf(id(1), id(4)), ohne)
        val liste = IsbnListe(
            1, "verkaufen",
            (1..4).map { ListenEintrag("9783000000010", id(it), null, Standort("K03"), null) },
        )
        assertEquals(listOf(id(2)), Sicht.listen(listOf(liste), ohne, buecher).single().eintraege.map { it.exemplar })
        assertEquals(emptyList<IsbnListe>(), Sicht.listen(listOf(liste), ohne + id(2), buecher))
    }

    /** contracts/README.md, „Besondere Bücher und Sperre": Noch nicht verarbeitet. */
    @Test
    fun entscheidungOhneDochVerkaufenHaeltAusDenListen() {
        val e = eingabe(1, Eingabe.EntscheidungBesonders(id(1), "behalten", listOf("geld")), 2_000)
        assertEquals(setOf(id(1)), Sicht.nichtImVerkauf(listOf(e), emptyList(), emptyMap()))
        val frei = eingabe(1, Eingabe.EntscheidungBesonders(id(1), "doch_verkaufen", listOf("geld")), 2_000)
        assertEquals(emptySet<String>(), Sicht.nichtImVerkauf(listOf(frei), emptyList(), emptyMap()))
    }

    @Test
    fun besondereZeigenDieEigeneEntscheidung() {
        val buch = BesonderesBuch(
            id(1), Standort("K03"), emptyList(), "Titel", null,
            listOf(Wertgrund("selten", "Grund", "Beleg", "regel", 0.5)), null, null, null,
        )
        val e = eingabe(1, Eingabe.EntscheidungBesonders(id(1), "familie", listOf("selten"), "Notiz"), 2_000)
        val neu = Sicht.besondere(listOf(buch), listOf(e)).single()
        assertEquals("familie", neu.entscheidung)
        assertEquals("Notiz", neu.notiz)
    }

    @Test
    fun posteingangStelltDasDringendeNachVorn() {
        val foto = EintragZeile(
            Quelle.RUECKMELDUNG, "foto", id(10), 10, Zeit.text(1_000),
            """{"aufnahme":"${id(500)}","bild":"${id(10)}","stand":"fehlgeschlagen","buecher":null,"meldung":"x"}""",
            true,
        )
        val kasten = EintragZeile(
            Quelle.RUECKMELDUNG, "kasten", id(11), 11, Zeit.text(1_000),
            """{"aufnahme":"${id(11)}","kasten":"K03","boeden":6,"buecher":168,"unsicher":9,"unlesbar":0,
            "luecken":[{"boden":"B4","hinweis":null}]}""",
            true,
        )
        val eintraege = listOf(
            buchEintrag(1).mitAusgabe("dnb"), buchEintrag(2, "unsicher"), buchEintrag(3, "unlesbar"), foto, kasten,
        )
        val p = Posteingang.aus(eintraege, Sicht.buecher(eintraege, emptyList()))
        assertEquals(listOf(id(10)), p.fehlgeschlagen.map { it.bild })
        assertEquals(listOf("B4"), p.luecken.single().luecken.map { it.boden })
        assertEquals(listOf(id(2), id(3)), p.unsicher.map { it.exemplar })
        assertEquals(listOf(id(1)), p.erkannt.map { it.exemplar })
    }

    /** Ohne bestimmte Ausgabe, aber mit Vorschlägen wartet ein Buch auf eine Antwort (Issue 71). */
    @Test
    fun sicherErkannteMitOffenerAusgabeStehenBeiDenOffenenFragen() {
        // Buch 1 hat seine Ausgabe, Buch 2 nur Vorschläge
        val eintraege = listOf(buchEintrag(1).mitAusgabe("dnb"), buchEintrag(2))
        val offen = Posteingang.aus(eintraege, Sicht.buecher(eintraege, emptyList()))
        assertEquals(listOf(id(2)), offen.unsicher.map { it.exemplar })
        assertEquals(listOf(id(1)), offen.erkannt.map { it.exemplar })
        val gewaehlt = eingabe(1, Eingabe.AusgabeBestaetigt(id(2), id(700)), 2_000)
        val danach = Posteingang.aus(eintraege, Sicht.buecher(eintraege, listOf(gewaehlt)))
        assertEquals(emptyList<String>(), danach.unsicher.map { it.exemplar })
    }

    /** Ein vorgemerktes Buch ohne Entscheidung ist eine offene Frage, auch wenn es sicher erkannt ist. */
    @Test
    fun unentschiedeneBesondereBuecherStehenBeiDenOffenenFragen() {
        val eintraege = listOf(buchEintrag(1), buchEintrag(2, vorgemerkt = true)).map { it.mitAusgabe("dnb") }
        val offen = Posteingang.aus(eintraege, Sicht.buecher(eintraege, emptyList()))
        assertEquals(listOf(id(2)), offen.unsicher.map { it.exemplar })
        val entschieden = eingabe(1, Eingabe.EntscheidungBesonders(id(2), "behalten", listOf("geld")), 2_000)
        val danach = Posteingang.aus(eintraege, Sicht.buecher(eintraege, listOf(entschieden)))
        assertEquals(emptyList<String>(), danach.unsicher.map { it.exemplar })
        assertEquals(listOf(id(1), id(2)), danach.erkannt.map { it.exemplar })
    }

    /**
     * contracts/README.md, „Freigabe": Mit ausgabe wirkt sie wie ausgabe_bestaetigt und läge über
     * jeder älteren Korrektur; null heißt nur „gesehen".
     * Regel aus contracts/README.md, „Ereignisse".
     */
    @Test
    fun dieFreigabeBestaetigtNurSicheresOhneKorrektur() {
        fun buch(erkennung: String) = Buch(
            id(1), id(500), Standort("K03", "B2"), erkennung,
            ausgabe = Kandidat(id(700), "dnb", null, emptyList(), "Titel", null, null, null, null, "de", null),
        )
        assertEquals(id(700), ausgabeZurFreigabe(buch("sicher")))
        assertEquals(null, ausgabeZurFreigabe(buch("unsicher")))
        assertEquals("schon bestätigt", null, ausgabeZurFreigabe(buch("sicher").copy(bestaetigt = true)))
    }

    @Test
    fun eigeneKorrekturWirdNichtUeberschrieben() {
        val korrektur = eingabe(1, Eingabe.AngabeKorrigiert(id(1), "titel", JsonPrimitive("Richtig")), 2_000)
        val buch = Sicht.buecher(listOf(buchEintrag(1).mitAusgabe("dnb")), listOf(korrektur)).getValue(id(1))
        assertEquals("Richtig", buch.titel)
        assertEquals(null, ausgabeZurFreigabe(buch))
    }

    @Test
    fun verarbeiteteKorrekturWirdNichtUeberschrieben() {
        // Die Pipeline leitet für eine Korrektur eine eigene Ausgabe mit quelle hand ab.
        val meldung = buchEintrag(1).mitAusgabe("dnb")
        assertEquals(id(700), ausgabeZurFreigabe(Sicht.buecher(listOf(meldung), emptyList()).getValue(id(1))))
        val eigene = listOf(meldung, ausgabeEintrag(701, "hand"), exemplarEintrag(1, id(701)))
        assertEquals(null, ausgabeZurFreigabe(Sicht.buecher(eigene, emptyList()).getValue(id(1))))
        // Auch wenn die andere Ausgabe noch nicht geladen ist.
        val andere = listOf(meldung, exemplarEintrag(1, id(702)))
        assertEquals(null, ausgabeZurFreigabe(Sicht.buecher(andere, emptyList()).getValue(id(1))))
        val vonHandGemeldet = listOf(buchEintrag(1).mitAusgabe("hand"))
        assertEquals(null, ausgabeZurFreigabe(Sicht.buecher(vonHandGemeldet, emptyList()).getValue(id(1))))
    }

    /** T9: die Sperrtabelle aus contracts/README.md, „Besondere Bücher und Sperre". */
    @Test
    fun sperrtabelleDesStatusDialogs() {
        val frei = Sicht.buecher(listOf(buchEintrag(1)), emptyList()).getValue(id(1))
        val offen = frei.copy(vorgemerkt = true)
        val entschieden = offen.copy(entscheidung = "behalten")
        for (zumAufloesen in listOf(true, false)) {
            assertEquals(emptySet<String>(), gesperrteStatus(frei, zumAufloesen))
            assertEquals(setOf("verkaufen", "spenden", "antiquariat", "abgegeben"), gesperrteStatus(offen, zumAufloesen))
            assertEquals(setOf("verkaufen"), gesperrteStatus(entschieden, zumAufloesen))
        }
    }
}

private fun EintragZeile.mitAusgabe(quelle: String) = copy(
    daten = daten.replace(
        "\"ausgabe\":null",
        """"ausgabe":{"ausgabe":"${id(700)}","quelle":"$quelle","katalognummer":null,"autoren":["A"],
            "titel":"Titel","verlag":null,"auflage":null,"erscheinungsjahr":null,"isbn":null,"sprache":"de",
            "begruendung":null}""",
    ),
)

internal fun ausgabeEintrag(
    n: Int,
    quelle: String,
    titel: String? = "Titel",
    autoren: List<String> = listOf("A"),
) = EintragZeile(
    Quelle.AENDERUNG, "ausgabe", id(n), n.toLong(), Zeit.text(2_000),
    """{"ausgabe":"${id(n)}","autoren":[${autoren.joinToString(",") { "\"$it\"" }}],"uebersetzer":[],
        "illustratoren":[],"titel":${titel?.let { "\"$it\"" }},"originaltitel":null,"originalsprache":null,
        "reihe":null,"band":null,"verlag":null,"auflage":null,"erscheinungsjahr":null,"druckjahr":null,
        "isbn":null,"sprache":"de","originalschreibweise":null,"umschrift":null,"quelle":"$quelle",
        "katalognummer":null}""",
    false,
)

internal fun exemplarEintrag(n: Int, ausgabe: String?, gelesen: String = "null") = EintragZeile(
    Quelle.AENDERUNG, "exemplar", id(n), 100L + n, Zeit.text(2_000),
    """{"exemplar":"${id(n)}","ausgabe":${ausgabe?.let { "\"$it\"" }},"aufnahme":"${id(500)}",
        "standort":{"kasten":"K03","boden":"B2"},"status":"offen","erkennung":"sicher","bestaetigt":false,
        "gelesen":{"autor":$gelesen,"titel":$gelesen,"verlag":$gelesen,"sprache":null},"zustand":null,
        "signiert":null,"widmung":null,"isbn_gescannt":null,"vorgemerkt":false,"entscheidung":null,"paket":null,
        "angenommen":null,"ruecken_bild":null}""",
    false,
)
