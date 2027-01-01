package io.github.tgd1975.kolophon.erfassung

import io.github.tgd1975.kolophon.api.BesonderesBuch
import io.github.tgd1975.kolophon.api.Eingabe
import io.github.tgd1975.kolophon.api.Standort
import io.github.tgd1975.kolophon.api.Wertgrund
import io.github.tgd1975.kolophon.api.Zeit
import io.github.tgd1975.kolophon.erfassung.daten.EintragZeile
import io.github.tgd1975.kolophon.erfassung.daten.EreignisZeile
import io.github.tgd1975.kolophon.erfassung.daten.Quelle
import io.github.tgd1975.kolophon.erfassung.daten.Zeitstempel
import io.github.tgd1975.kolophon.erfassung.daten.Zustand
import io.github.tgd1975.kolophon.erfassung.fach.Posteingang
import io.github.tgd1975.kolophon.erfassung.fach.Sicht
import io.github.tgd1975.kolophon.erfassung.ui.feldwert
import io.github.tgd1975.kolophon.erfassung.ui.speicherbar
import io.github.tgd1975.kolophon.erfassung.ui.vorher
import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.JsonNull
import kotlinx.serialization.json.JsonPrimitive
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Test

private fun id(n: Int) = "00000000-0000-4000-8000-%012d".format(n)

private fun eingabe(n: Int, e: Eingabe) = EreignisZeile(
    id(1000 + n), n.toLong(), id(900), "probe-a", e.art, e.daten().toString(),
    Zeitstempel(2_000L + n, 0, 1), Zustand.WARTET,
)

private fun meldung(n: Int, vorgemerkt: Boolean = false) = EintragZeile(
    Quelle.RUECKMELDUNG, "buch", id(n), n.toLong(), Zeit.text(1_000),
    """{"exemplar":"${id(n)}","aufnahme":"${id(500)}","standort":{"kasten":"K03","boden":"B2"},
    "erkennung":"sicher","bestaetigt":false,"autor":"Gelesene Autorin","titel":"Gelesen","verlag":"Gelesen",
    "sprache":"de","schrift":"Latn","ausgabe":null,"vorschlaege":[],"vorgemerkt":$vorgemerkt,"ruecken_bild":null}""",
    false,
)

private fun besonders(n: Int, vararg arten: String) = BesonderesBuch(
    id(n), Standort("K03"), emptyList(), null, null,
    arten.map { Wertgrund(it, "Erfunden", "Erfunden", "regel", null) }, null, null, null,
)

class RegelnSichtTest {
    /** A4: Was ein Mensch geleert hat (quelle hand), füllt nichts Gelesenes wieder auf. */
    @Test
    fun vonHandGeleerteAngabenBleibenLeer() {
        val eintraege = listOf(
            meldung(1),
            ausgabeEintrag(701, "hand", titel = null, autoren = emptyList()),
            exemplarEintrag(1, id(701), gelesen = "\"Gelesen\""),
        )
        val buch = Sicht.buecher(eintraege, emptyList()).getValue(id(1))
        assertNull(buch.titel)
        assertNull(buch.autor)
        assertNull(buch.verlag)
        // Eine Ausgabe aus dem Katalog lässt Gelesenes stehen, wo sie nichts weiß.
        val katalog = listOf(meldung(1), ausgabeEintrag(701, "dnb", titel = null), exemplarEintrag(1, id(701)))
        assertEquals("Gelesen", Sicht.buecher(katalog, emptyList()).getValue(id(1)).titel)
    }

    /** P6: Die Felder beginnen mit den Angaben der Ausgabe, Namen mit Beistrich bleiben ganz. */
    /** TN5: Eine Freigabe mit Ausgabe bestätigt, eine mit null heißt „nur gesehen“. */
    @Test
    fun freigabeMitAusgabeBestaetigtOhneNichts() {
        fun bestaetigt(ausgabe: String?) = Sicht.buecher(
            listOf(meldung(1)),
            listOf(eingabe(1, Eingabe.Freigegeben("K03", "B2", listOf(Eingabe.Gesehen(id(1), ausgabe))))),
        ).getValue(id(1)).bestaetigt
        assertEquals(true, bestaetigt(id(700)))
        assertEquals(false, bestaetigt(null))
    }

    @Test
    fun korrekturBeginntMitDenAngabenDerAusgabeUndAutorenAlsListe() {
        val eintraege = listOf(
            meldung(1),
            ausgabeEintrag(701, "dnb", autoren = listOf("Probe, Erika", "Muster, Max")),
            exemplarEintrag(1, id(701)),
        )
        val buch = Sicht.buecher(eintraege, emptyList()).getValue(id(1))
        assertEquals("Probe, Erika\nMuster, Max", vorher(buch, "autoren"))
        assertEquals("de", vorher(buch, "sprache"))
        assertNull("unverändert wird nichts gesendet", speicherbar(buch, "autoren", vorher(buch, "autoren")))
        assertEquals(
            JsonArray(listOf(JsonPrimitive("Probe, Erika"))),
            speicherbar(buch, "autoren", "Probe, Erika"),
        )
    }

    @Test
    fun nachEinerEigenenKorrekturBeginntDasFeldMitIhr() {
        val namen = JsonArray(listOf(JsonPrimitive("Neu, Nina")))
        val eingaben = listOf(
            eingabe(1, Eingabe.AngabeKorrigiert(id(1), "autoren", namen)),
            eingabe(2, Eingabe.AngabeKorrigiert(id(1), "verlag", JsonNull)),
        )
        val buch = Sicht.buecher(listOf(meldung(1)), eingaben).getValue(id(1))
        assertEquals("Neu, Nina", vorher(buch, "autoren"))
        assertEquals("", vorher(buch, "verlag"))
    }

    /** P8, contracts/README.md, „Besondere Bücher und Sperre": Eine offene ISBN-Korrektur nimmt nur aus den ISBN-Listen. */
    @Test
    fun offeneIsbnKorrekturNimmtNurAusDenIsbnListen() {
        val eingaben = listOf(
            eingabe(1, Eingabe.AngabeKorrigiert(id(1), "isbn", JsonNull)),
            eingabe(2, Eingabe.AngabeKorrigiert(id(2), "titel", JsonPrimitive("x"))),
        )
        assertEquals(setOf(id(1)), Sicht.nichtInListen(eingaben))
        assertEquals(emptySet<String>(), Sicht.nichtImVerkauf(eingaben, emptyList(), emptyMap()))
    }

    /** contracts/README.md, „Besondere Bücher und Sperre": doch_verkaufen gilt nur für die genannten Arten. */
    @Test
    fun dochVerkaufenEntsperrtNurWennAlleGruendeGenanntSind() {
        fun gesperrt(vararg ereignisse: Eingabe, gruende: List<BesonderesBuch> = listOf(besonders(1, "geld", "selten"))) =
            Sicht.buecher(
                listOf(meldung(1, vorgemerkt = true)), ereignisse.mapIndexed { i, e -> eingabe(i, e) },
                besondere = gruende,
            ).getValue(id(1)).vorgemerkt

        fun dochVerkaufen(vararg arten: String) = Eingabe.EntscheidungBesonders(id(1), "doch_verkaufen", arten.toList())

        assertEquals(true, gesperrt(dochVerkaufen("geld")))
        assertEquals(false, gesperrt(dochVerkaufen("geld", "selten")))
        // Die eigene Vormerkung zählt mit.
        val eigene = Eingabe.Vorgemerkt(exemplar = id(1), artDesWerts = "persoenlich")
        assertEquals(true, gesperrt(eigene, dochVerkaufen("geld", "selten")))
        assertEquals(false, gesperrt(eigene, dochVerkaufen("geld", "selten", "persoenlich")))
        // Unbekannte Gründe heißen: gesperrt bleibt gesperrt.
        assertEquals(true, gesperrt(dochVerkaufen("geld"), gruende = emptyList()))
    }

    /** Entschieden und ohne bekannten Grund, etwa nach einem alten Grund der KI: Dann hält nur die Entscheidung. */
    @Test
    fun dochVerkaufenGibtEinEntschiedenesBuchOhneGruendeSofortFrei() {
        fun nach(
            vararg arten: List<String>, gruende: List<BesonderesBuch> = emptyList(), vorher: String? = "behalten",
        ) = Sicht.buecher(
            listOf(meldung(1, vorgemerkt = true)),
            (listOfNotNull(vorher?.let { Eingabe.EntscheidungBesonders(id(1), it, emptyList()) }) +
                arten.map { Eingabe.EntscheidungBesonders(id(1), "doch_verkaufen", it) })
                .mapIndexed { i, e -> eingabe(i, e) },
            besondere = gruende,
        ).getValue(id(1))

        val frei = nach(emptyList())
        assertEquals(false, frei.vorgemerkt)
        assertEquals("doch_verkaufen", frei.entscheidung)
        // Mit einem Grund, den die Freigabe nicht nennt, bleibt es gesperrt.
        assertEquals(true, nach(emptyList(), gruende = listOf(besonders(1, "geld"))).unentschieden)
        // Ohne Entscheidung davor oder mit einer Art, die hier niemand kennt, lässt es sich nicht prüfen.
        assertEquals(true, nach(emptyList(), vorher = null).unentschieden)
        assertEquals(true, nach(listOf("geld")).unentschieden)
    }

    /** P11 */
    @Test
    fun abgegebeneBuecherStehenNichtMehrImPosteingang() {
        val eintraege = listOf(meldung(1), meldung(2))
        val weg = listOf(eingabe(1, Eingabe.StatusGeaendert(id(1), "abgegeben")))
        val p = Posteingang.aus(eintraege, Sicht.buecher(eintraege, weg))
        assertEquals(listOf(id(2)), (p.erkannt + p.unsicher).map { it.exemplar })
    }

    /** T20: Was sich nicht lesen lässt, wird gezählt statt still verworfen. */
    @Test
    fun unlesbareEintraegeWerdenGezaehlt() {
        val kaputt = listOf(
            EintragZeile(Quelle.RUECKMELDUNG, "buch", id(7), 7, Zeit.text(1), """{"neu":true}""", false),
            EintragZeile(Quelle.AENDERUNG, "exemplar", id(8), 8, Zeit.text(1), "{}", false),
            EintragZeile(Quelle.RUECKMELDUNG, "foto", id(9), 9, Zeit.text(1), "{}", false),
            EintragZeile(Quelle.RUECKMELDUNG, "eine_neue_art", id(6), 6, Zeit.text(1), "{}", false),
        )
        assertEquals(3, Sicht.unlesbare(kaputt + meldung(1)))
    }

    /** T15: Eigene Eingaben sind sofort sichtbar. */
    @Test
    fun standortIsbnPaketUndFreigabeSindSofortSichtbar() {
        val eingaben = listOf(
            eingabe(1, Eingabe.StandortGeaendert(id(1), Standort("K09", "B1"))),
            eingabe(2, Eingabe.IsbnGescannt("9783000000010", id(1))),
            eingabe(3, Eingabe.PaketZugeordnet(id(1), "P2")),
        )
        val buch = Sicht.buecher(listOf(meldung(1)), eingaben).getValue(id(1))
        assertEquals(Standort("K09", "B1"), buch.standort)
        assertEquals("9783000000010", buch.isbn)
        assertEquals("P2", buch.paket)
        assertEquals("9783000000010", vorher(buch, "isbn"))
    }

    /** T17: Eine Korrektur mit falscher Prüfziffer wird gar nicht erst angeboten. */
    @Test
    fun korrigierteIsbnWirdGeprueft() {
        assertNull(feldwert("isbn", "9783000000011"))
        assertNull(feldwert("isbn", "12345"))
        assertEquals(JsonPrimitive("9783000000010"), feldwert("isbn", "978-3-00-000001-0"))
        assertEquals(JsonNull, feldwert("isbn", "  "))
    }
}
