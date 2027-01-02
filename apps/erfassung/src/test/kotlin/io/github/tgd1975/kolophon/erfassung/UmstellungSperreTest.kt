package io.github.tgd1975.kolophon.erfassung

import io.github.tgd1975.kolophon.api.Eingabe
import io.github.tgd1975.kolophon.api.Standort
import io.github.tgd1975.kolophon.erfassung.ui.beobachte
import kotlinx.coroutines.flow.first
import kotlinx.coroutines.runBlocking
import org.junit.After
import org.junit.Assert.assertEquals
import org.junit.Before
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.RobolectricTestRunner

/**
 * Eine Vormerkung im neuen Foto sperrt am Handy auch Umgestelltes und die Kandidaten einer offenen
 * Frage, obwohl beide die Kennung einer anderen Aufnahme tragen: in Paketen, Listen und Vorschlägen.
 */
@RunWith(RobolectricTestRunner::class)
class UmstellungSperreTest {
    private val u = Umgebung()

    private fun id(n: Int) = "00000000-0000-4000-8000-%012d".format(n)

    /** Umgestellt von R1-A nach R1-B. */
    private val umgestellt = id(21)
    /** Kandidat der Frage, deren Sichtung in R1-B liegt; steht selbst in R1-A. */
    private val kandidat = id(25)
    /** Steht in R1-A, Kandidat nur der Frage zu K09. */
    private val anderswo = id(27)

    private val alle = listOf(umgestellt, kandidat, anderswo)

    @After
    fun ende() = u.ende()

    /** Alle drei stehen in einem Paket, einer ISBN-Liste und bei den Vorschlägen. */
    @Before
    fun richteEin() {
        u.server.rueckmeldungen += Umstellbeispiel.meldungen
        u.server.rueckmeldungen += listOf(Umstellbeispiel.buch(25, "R1-A"), Umstellbeispiel.buch(27, "R1-A"))
        val eintraege = alle.joinToString(",") {
            """{"isbn":"9780000000002","exemplar":"$it","titel":null,"standort":{"kasten":"R1-A"},"paket":"P1"}"""
        }
        u.server.listen = """{"stand":null,"listen":[{"liste":1,"weg":"verkaufen","eintraege":[$eintraege]}]}"""
        val vorschlaege = alle.joinToString(",") {
            """{"exemplar":"$it","standort":{"kasten":"R1-A"},"titel":null,"autoren":[],"ruecken_bild":null,
            "weg":"verkaufen","hinweis":null,"begruendung":null,"zurueckgehalten":false,"isbn":null,
            "isbn_aus_scan":false,"status":"verkaufen"}"""
        }
        u.server.vorschlaege = """{"stand":null,"eintraege":[$vorschlaege],"weiter":null}"""
        u.laufe()
        runBlocking { alle.forEach { u.speicher.gib(Eingabe.PaketZugeordnet(it, "P1")) } }
        u.server.netzAus = true
    }

    private fun gib(eingabe: Eingabe) = runBlocking {
        u.uhr.vergehe(1_000)
        u.speicher.gib(eingabe)
    }

    /** Ein neues Regalfoto in diesem Kasten, darin eine Vormerkung. */
    private fun merkeImFoto(kasten: String, boden: String? = "B2") = runBlocking {
        val aufnahme = u.speicher.beginne("regalfoto", Standort(kasten, boden))
        val bild = u.speicher.fuegeHinzu(aufnahme, u.bild())
        u.speicher.schliesse(aufnahme)
        gib(Eingabe.Vorgemerkt(bild = bild))
    }

    /** Paket, Liste und Vorschläge nennen genau diese noch. */
    private fun frei(vararg erwartet: String) {
        val stand = runBlocking { beobachte(u.db).first() }
        val soll = erwartet.toSet()
        assertEquals("Paket", soll, stand.pakete.flatMap { it.buecher }.map { it.exemplar }.toSet())
        assertEquals("Liste", soll, stand.listen.flatMap { it.eintraege }.map { it.exemplar }.toSet())
        assertEquals("Vorschläge", soll, stand.vorschlaege.map { it.exemplar }.toSet())
    }

    @Test
    fun ohneVormerkungIstAllesFrei() = frei(umgestellt, kandidat, anderswo)

    @Test
    fun imNeuenFotoSperrtSieDasUmgestellteUndDenKandidaten() {
        merkeImFoto("R1-B")
        frei(anderswo)
    }

    @Test
    fun einKandidatIstAuchOhneBuchInSeinemKastenGesperrt() {
        // Die Sichtung der zweiten Frage liegt in K09, ihr Kandidat steht in R1-A.
        merkeImFoto("K09")
        frei(umgestellt, kandidat)
    }

    @Test
    fun dochZweiBuecherDanachHebtDieSperreNichtAuf() {
        merkeImFoto("R1-B")
        gib(Eingabe.DochZweiBuecher(Umstellbeispiel.UMSTELLUNG_PASST))
        frei(anderswo)
    }

    @Test
    fun auchSchonWeggestelltTrifftSieDasBuch() {
        gib(Eingabe.DochZweiBuecher(Umstellbeispiel.UMSTELLUNG_PASST))
        merkeImFoto("R1-B")
        frei(anderswo)
    }

    @Test
    fun auchNachEinemNeuenStandortVonHand() {
        gib(Eingabe.StandortGeaendert(umgestellt, Standort("R1-C")))
        merkeImFoto("R1-B")
        frei(anderswo)
    }

    /** Die Sichtung und der neue Platz liegen auf B2: Ein Foto von B1 zeigt keinen davon. */
    @Test
    fun einFotoEinesBodensLaesstDieAnderenBoedenFrei() {
        merkeImFoto("R1-B", "B1")
        frei(umgestellt, kandidat, anderswo)
    }

    @Test
    fun einFotoOhneBodenSperrtDenGanzenKasten() {
        merkeImFoto("R1-B", boden = null)
        frei(anderswo)
    }

    @Test
    fun einBuchOhneBodenKannAufJedemBodenStehen() {
        gib(Eingabe.StandortGeaendert(anderswo, Standort("R1-B")))
        merkeImFoto("R1-B", "B1")
        frei(umgestellt, kandidat)
    }

    @Test
    fun einFruehererPlatzAufEinemAnderenBodenBleibtFrei() {
        gib(Eingabe.StandortGeaendert(umgestellt, Standort("R1-C", "B3")))
        merkeImFoto("R1-B", "B1")
        frei(umgestellt, kandidat, anderswo)
    }
}
