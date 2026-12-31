package io.github.tgd1975.kolophon.erfassung

import io.github.tgd1975.kolophon.api.Eingabe
import io.github.tgd1975.kolophon.erfassung.abgleich.Abgleich
import io.github.tgd1975.kolophon.erfassung.abgleich.Ergebnis
import io.github.tgd1975.kolophon.erfassung.abgleich.Lauf
import io.github.tgd1975.kolophon.erfassung.abgleich.Uhr
import io.github.tgd1975.kolophon.erfassung.ui.beobachte
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.flow.first
import kotlinx.coroutines.runBlocking
import okhttp3.mockwebserver.MockResponse
import org.junit.After
import org.junit.Assert.assertEquals
import org.junit.Assert.assertThrows
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.RobolectricTestRunner

private fun id(n: Int) = "00000000-0000-4000-8000-%012d".format(n)

/** Was auch immer der Server schickt: kein Absturz. */
@RunWith(RobolectricTestRunner::class)
class RobustTest {
    private val u = Umgebung()
    private val server = u.server

    @After fun ende() = u.ende()

    private fun stand() = runBlocking { beobachte(u.db).first() }

    private fun vorschlag(n: Int, titel: String = "Erfundener Titel $n") =
        """{"exemplar":"${id(n)}","standort":{"kasten":"K03"},"titel":"$titel","autoren":["Erfundene Autorin"],
        "ruecken_bild":null,"weg":"verkaufen","hinweis":null,"begruendung":"${"Weil. ".repeat(20)}",
        "zurueckgehalten":false,"isbn":null,"isbn_aus_scan":false,"status":"verkaufen"}"""

    private fun vorschlaege(eintraege: List<String>) =
        """{"stand":null,"eintraege":[${eintraege.joinToString(",")}],"weiter":null}"""

    private fun info(stand: String) = MockResponse().setBody(
        """{"backend":"lokal","version":"0.1.0","api":"v1","mindestversion_app":"0.1.0",
        "faehigkeiten":["events"],"sammlung":{"kennung":"probe-a","name":"Probe","zweck":"aufloesen"},
        "stand":"$stand","datenbestand":"${server.datenbestand}","letzte_aenderung":0,"letzte_rueckmeldung":0,
        "grenzen":{"bild_bytes":5000000,"bild_pixel":16000000,"bilder_je_aufnahme":200,"json_bytes":1000000}}""",
    )

    @Test
    fun unlesbarerStandIstKeinAbsturz() {
        runBlocking { u.speicher.gib(Eingabe.Vorgemerkt(exemplar = id(1))) }
        server.stoerung = { if (it == "GET /v1/info") info("irgendwann") else null }
        assertEquals(Ergebnis.FERTIG, u.laufe().ergebnis)
        assertEquals("ohne Stand wird nichts vergessen", 1, stand().ereignisse.size)
    }

    @Test
    fun unerwarteteAusnahmeHeisstSpaeter() {
        val abgleich = Abgleich(u.db, u.dateien, u.klient(), Uhr { error("kaputt") }, "probe-a")
        assertEquals(Lauf(Ergebnis.SPAETER, "unerwartet"), runBlocking { abgleich.laufe() })
    }

    @Test
    fun abbrechenBleibtAbbrechen() {
        val abgleich = Abgleich(u.db, u.dateien, u.klient(), Uhr { throw CancellationException() }, "probe-a")
        assertThrows(CancellationException::class.java) { runBlocking { abgleich.laufe() } }
    }

    @Test
    fun tausendeVorschlaegeBleibenLesbar() {
        server.vorschlaege = vorschlaege((1..6_000).map { vorschlag(it) })
        assertEquals(Ergebnis.FERTIG, u.laufe().ergebnis)
        assertEquals(6_000, stand().vorschlaege.size)
        // Android liest eine Zeile nur bis etwa 2 MB.
        val zeilen = u.db.openHelper.readableDatabase.query("SELECT MAX(LENGTH(inhalt)) FROM ablage")
        zeilen.use {
            it.moveToFirst()
            assertEquals(true, it.getInt(0) <= 500_000)
        }
    }

    @Test
    fun dasselbeExemplarStehtNurEinmalDa() {
        server.vorschlaege = vorschlaege(listOf(vorschlag(1), vorschlag(2), vorschlag(1, "Noch einmal")))
        val eintrag = """{"isbn":"9783000000010","exemplar":"${id(1)}","titel":null,"standort":{"kasten":"K03"},"paket":null}"""
        server.listen = """{"stand":null,"listen":[{"liste":1,"weg":"verkaufen","eintraege":[$eintrag,$eintrag]}]}"""
        val besonders = """{"exemplar":"${id(3)}","standort":{"kasten":"K03"},"autoren":[],"titel":null,
            "ruecken_bild":null,"gruende":[{"art_des_werts":"selten","grund":"Erfunden","beleg":"Erfunden","quelle":"regel","sicherheit":null}],"entscheidung":null,"entschieden":null,"notiz":null}"""
        server.besondere = """{"stand":null,"buecher":[$besonders,$besonders]}"""
        u.laufe()
        assertEquals(listOf(id(1), id(2)), stand().vorschlaege.map { it.exemplar })
        assertEquals(1, stand().listen.single().eintraege.size)
        assertEquals(1, stand().besondere.size)
    }
}
