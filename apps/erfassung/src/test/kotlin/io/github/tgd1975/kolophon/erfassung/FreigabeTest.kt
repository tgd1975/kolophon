package io.github.tgd1975.kolophon.erfassung

import io.github.tgd1975.kolophon.api.Eingabe
import io.github.tgd1975.kolophon.api.Standort
import io.github.tgd1975.kolophon.api.VerkaufsVorschlag
import io.github.tgd1975.kolophon.erfassung.daten.AufnahmeZeile
import io.github.tgd1975.kolophon.erfassung.daten.EreignisZeile
import io.github.tgd1975.kolophon.erfassung.daten.Zeitstempel
import io.github.tgd1975.kolophon.erfassung.ui.Stand
import io.github.tgd1975.kolophon.erfassung.ui.offeneFreigabe
import kotlinx.serialization.json.JsonPrimitive
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

private const val BUCH = "00000000-0000-4000-8000-000000000001"
private const val ANDERES = "00000000-0000-4000-8000-000000000002"
private const val ISBN_A = "9783000000010"
private const val ISBN_B = "9783000000027"
private const val AUSGABE_A = "00000000-0000-4000-8000-00000000000a"
private const val AUSGABE_B = "00000000-0000-4000-8000-00000000000b"

/** contracts/README.md, „Verfall der Freigabe“: Was nach einer Freigabe unterwegs sie aufhebt. */
class FreigabeTest {
    private val freigabe = Eingabe.EntscheidungBesonders(BUCH, "doch_verkaufen", emptyList(), null)

    private fun korrektur(wert: String) = Eingabe.AngabeKorrigiert(BUCH, "verlag", JsonPrimitive(wert))

    private fun scan(isbn: String) = Eingabe.IsbnGescannt(isbn, BUCH)

    private fun ausgabe(ausgabe: String) = Eingabe.AusgabeBestaetigt(BUCH, ausgabe)

    private fun kasten(ausgabe: String?) =
        Eingabe.Freigegeben("K03", null, listOf(Eingabe.Gesehen(BUCH, ausgabe)))

    private fun zeit(wand: Long) = Zeitstempel(wand, 0, 1)

    /** Die Eingaben in dieser Reihenfolge, je eine Sekunde auseinander. */
    private fun ereignisse(vararg eingaben: Eingabe) = eingaben.mapIndexed { i, e ->
        EreignisZeile(
            "kennung-$i", i.toLong(), "geraet", "probe", e.art, e.daten().toString(), zeit(1_000L * (i + 1)),
        )
    }

    private fun aufnahme(begonnen: Long, abgeschlossen: Long?, endgueltig: Boolean = false) = AufnahmeZeile(
        "aufnahme", "buch", "{}", BUCH, "geraet", 1, zeit(begonnen), abgeschlossen?.let(::zeit),
        endgueltig = endgueltig,
    )

    private fun vorschlag(isbn: String?, ausScan: Boolean) = VerkaufsVorschlag(
        BUCH, Standort("K03"), null, emptyList(), null, null, "Von Hand prüfen", null, false, isbn, ausScan, "offen",
    )

    private fun gilt(
        vararg eingaben: Eingabe,
        aufnahmen: List<AufnahmeZeile> = emptyList(),
        vorschlag: VerkaufsVorschlag = vorschlag(null, false),
    ) = Stand(ereignisse = ereignisse(*eingaben), aufnahmen = aufnahmen, vorschlaege = listOf(vorschlag))
        .offeneFreigabe(BUCH) != null

    @Test
    fun eineKorrekturNachDerFreigabeHebtSieAuf() {
        assertTrue(gilt(freigabe))
        assertFalse(gilt(freigabe, korrektur("Erfunden")))
        assertFalse(gilt(korrektur("Erfunden"), freigabe, korrektur("Anders erfunden")))
    }

    @Test
    fun dasselbeNochEinmalZaehltNicht() {
        assertTrue(gilt(korrektur("Erfunden"), freigabe, korrektur("Erfunden")))
        assertTrue(gilt(scan(ISBN_A), freigabe, scan(ISBN_A)))
        assertTrue(gilt(ausgabe(AUSGABE_A), freigabe, ausgabe(AUSGABE_A)))
    }

    @Test
    fun derErsteScanUndDieErsteAusgabeHebenNichtsAuf() {
        assertTrue(gilt(freigabe, scan(ISBN_A), scan(ISBN_A)))
        assertTrue(gilt(freigabe, ausgabe(AUSGABE_A)))
        assertTrue(gilt(freigabe, kasten(AUSGABE_A)))
        assertTrue(gilt(freigabe, kasten(null)))
    }

    @Test
    fun einAndererScanAlsDerVorigeHebtSieAuf() {
        assertFalse(gilt(freigabe, scan(ISBN_A), scan(ISBN_B)))
        assertFalse(gilt(scan(ISBN_A), freigabe, scan(ISBN_B)))
        // Der vorige Scan liegt schon beim Server.
        assertFalse(gilt(freigabe, scan(ISBN_B), vorschlag = vorschlag(ISBN_A, true)))
    }

    /** Verglichen wird nur mit einem Scan; was die KI las oder der Katalog nannte, zählt nicht. */
    @Test
    fun eineIsbnAusDemKatalogIstKeinVorigerScan() {
        assertTrue(gilt(freigabe, scan(ISBN_B), vorschlag = vorschlag(ISBN_A, false)))
    }

    @Test
    fun eineAndereAusgabeAlsDieVorigeHebtSieAuf() {
        assertFalse(gilt(ausgabe(AUSGABE_A), freigabe, ausgabe(AUSGABE_B)))
        assertFalse(gilt(ausgabe(AUSGABE_A), freigabe, kasten(AUSGABE_B)))
        assertFalse(gilt(freigabe, kasten(AUSGABE_A), ausgabe(AUSGABE_B)))
    }

    /** Eine Aufnahme zählt mit ihrem Abschluss. Die Freigabe liegt bei 1 000. */
    @Test
    fun eineAufnahmeZaehltMitIhremAbschluss() {
        assertFalse(gilt(freigabe, aufnahmen = listOf(aufnahme(500, 1_500))))
        assertFalse(gilt(freigabe, aufnahmen = listOf(aufnahme(1_200, 1_500))))
        assertTrue(gilt(freigabe, aufnahmen = listOf(aufnahme(200, 500))))
        assertTrue(gilt(freigabe, aufnahmen = listOf(aufnahme(1_500, null))))
        // Was der Server nie nimmt, ist keine Aufnahme des Buchs.
        assertTrue(gilt(freigabe, aufnahmen = listOf(aufnahme(500, 1_500, endgueltig = true))))
    }

    @Test
    fun nurEineFreigabeIstEine() {
        assertFalse(gilt())
        assertFalse(gilt(freigabe, Eingabe.EntscheidungBesonders(BUCH, "behalten", emptyList(), null)))
    }

    @Test
    fun dieFreigabeEinesAnderenBuchsGiltNichtFuerDieses() {
        assertFalse(gilt(Eingabe.EntscheidungBesonders(ANDERES, "doch_verkaufen", emptyList(), null)))
    }

    @Test
    fun wasEinAnderesBuchBetrifftHebtNichtsAuf() {
        assertTrue(gilt(freigabe, Eingabe.AngabeKorrigiert(ANDERES, "verlag", JsonPrimitive("Erfunden"))))
        assertTrue(gilt(freigabe, aufnahmen = listOf(aufnahme(500, 1_500).copy(exemplar = ANDERES))))
        val fremd = Eingabe.Freigegeben("K03", null, listOf(Eingabe.Gesehen(ANDERES, AUSGABE_B)))
        assertTrue(gilt(ausgabe(AUSGABE_A), freigabe, fremd))
    }

    /** Ohne Ausgabe sagt die Kastenfreigabe über das Buch nichts Neues. */
    @Test
    fun eineKastenfreigabeOhneAusgabeHebtNichtsAuf() {
        assertTrue(gilt(ausgabe(AUSGABE_A), freigabe, kasten(null)))
    }
}
