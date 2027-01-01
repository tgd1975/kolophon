package io.github.tgd1975.kolophon.erfassung

import io.github.tgd1975.kolophon.api.Kandidat
import io.github.tgd1975.kolophon.api.Rueckmeldungen
import io.github.tgd1975.kolophon.api.BuchMeldung
import io.github.tgd1975.kolophon.api.VertragJson
import io.github.tgd1975.kolophon.api.test.Vertrag
import io.github.tgd1975.kolophon.erfassung.daten.EintragZeile
import io.github.tgd1975.kolophon.erfassung.daten.Quelle
import io.github.tgd1975.kolophon.erfassung.fach.Sicht
import io.github.tgd1975.kolophon.erfassung.fach.Unterschiede
import io.github.tgd1975.kolophon.erfassung.fach.unterschiede
import io.github.tgd1975.kolophon.erfassung.ui.merkmale
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

private fun kandidat(
    n: Int,
    jahr: Int? = 2009,
    verlag: String? = "Muster Verlag",
    einband: String? = null,
    seiten: Int? = null,
    hoehe: Double? = null,
    auflage: String? = null,
    titel: String? = "Die Gezeiten",
) = Kandidat(
    "a$n", "dnb", null, listOf("Aurelia Fantasius"), titel, verlag, auflage, jahr, "978000000000$n", "de", null,
    einband, seiten, hoehe,
)

private fun zeilen(vararg k: Kandidat): List<List<String>> {
    val u = unterschiede(k.toList())
    return k.map { merkmale(it, u) }
}

class AusgabenwahlTest {
    @Test
    fun jahrUndVerlagImmerSonstNurWasUnterscheidet() {
        assertEquals(
            listOf(
                listOf("2009", "Muster Verlag", "gebunden", "320 Seiten"),
                listOf("2011", "Muster Verlag", "broschiert", "384 Seiten"),
            ),
            zeilen(
                kandidat(1, 2009, einband = "gebunden", seiten = 320, hoehe = 21.0, auflage = "1. Auflage"),
                kandidat(2, 2011, einband = "broschiert", seiten = 384, hoehe = 21.0, auflage = "1. Auflage"),
            ),
        )
    }

    @Test
    fun hoeheUndAuflageWennSieAbweichen() {
        assertEquals(
            listOf(
                listOf("2009", "Muster Verlag", "21 cm", "1. Auflage"),
                listOf("2009", "Muster Verlag", "18,5 cm", "2. Auflage"),
            ),
            zeilen(
                kandidat(1, hoehe = 21.0, auflage = "1. Auflage"),
                kandidat(2, hoehe = 18.5, auflage = "2. Auflage"),
            ),
        )
    }

    /** Fehlt eine Angabe, ist sie leer. Was die andere Ausgabe nennt, hilft trotzdem beim Erkennen. */
    @Test
    fun unbekanntesWirdNichtGezeigt() {
        assertEquals(
            listOf(listOf("2009", "Muster Verlag", "gebunden", "1 Seite"), listOf("Muster Verlag")),
            zeilen(kandidat(1, einband = "gebunden", seiten = 1), kandidat(2, jahr = null)),
        )
        // Ein neuer Wert des Servers, den die App nicht kennt
        assertEquals(listOf("2009", "Muster Verlag"), zeilen(kandidat(1, einband = "geheftet"), kandidat(2))[0])
    }

    @Test
    fun titelNurWennErSichUnterscheidet() {
        assertFalse(unterschiede(listOf(kandidat(1), kandidat(2))).titel)
        val u = unterschiede(listOf(kandidat(1), kandidat(2, titel = "Die Gezeiten. Roman")))
        assertTrue(u.titel)
        assertFalse(u.autoren || u.sprache || u.quelle)
        assertEquals(
            Unterschiede(false, false, false, false, false, false, false, false),
            unterschiede(listOf(kandidat(1), kandidat(2))),
        )
    }

    private fun buch(daten: String) = Sicht.buecher(
        listOf(EintragZeile(Quelle.RUECKMELDUNG, "buch", "x", 1, "2030-01-01T00:00:00Z", daten, false)), emptyList(),
    ).values.single()

    private fun beispiel(datei: String) =
        VertragJson.decodeFromString<Rueckmeldungen>(Vertrag.beispiel("api/$datei")).eintraege
            .first { it.art == "buch" && !it.geloescht }.daten!!.toString()

    @Test
    fun dasBeispielDesVertragsKommtAmBuchAn() {
        val buch = buch(beispiel("Rueckmeldungen--ausgaben.json"))
        assertTrue(buch.mehrAusgaben)
        assertEquals(listOf("gebunden", "broschiert", null), buch.vorschlaege.map { it.einband })
        assertEquals(listOf(320, 384, null), buch.vorschlaege.map { it.seiten })
        assertEquals(listOf(21.0, 18.5, null), buch.vorschlaege.map { it.hoehe_cm })
    }

    /** Ein älterer Server schickt nichts davon. */
    @Test
    fun ohneDieNeuenAngabenBleibtAllesLeer() {
        val buch = buch(beispiel("Rueckmeldungen.json"))
        assertFalse(buch.mehrAusgaben)
        val k = VertragJson.decodeFromString<BuchMeldung>(beispiel("Rueckmeldungen.json")).vorschlaege.single()
        assertEquals(listOf(null, null, null), listOf(k.einband, k.seiten, k.hoehe_cm))
    }
}
