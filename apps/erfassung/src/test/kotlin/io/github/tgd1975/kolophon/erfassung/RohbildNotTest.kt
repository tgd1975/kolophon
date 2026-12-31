package io.github.tgd1975.kolophon.erfassung

import android.content.Context
import androidx.test.core.app.ApplicationProvider
import io.github.tgd1975.kolophon.api.Sammlung
import io.github.tgd1975.kolophon.api.Standort
import io.github.tgd1975.kolophon.api.VertragJson
import io.github.tgd1975.kolophon.erfassung.abgleich.Ablage
import io.github.tgd1975.kolophon.erfassung.daten.schreibeLang
import io.github.tgd1975.kolophon.erfassung.fach.Rohbilder
import kotlinx.coroutines.runBlocking
import org.junit.After
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Before
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.RobolectricTestRunner
import java.io.File

/** SN1: Ein Rohbild, das sich nicht eintragen lässt, bringt nichts durcheinander und geht nie von selbst verloren. */
@RunWith(RobolectricTestRunner::class)
class RohbildNotTest {
    private val context: Context = ApplicationProvider.getApplicationContext()
    private val sammlung = "probe-${System.nanoTime()}"
    private val uhr = TestUhr(1_800_000_000_000L)

    /** Was beim Verkleinern je Inhalt geschieht. */
    private var fehler: (String) -> Throwable? = { null }
    private val versucht = mutableListOf<String>()
    private val behaelter = Behaelter(context) { jpeg, _, _ ->
        val inhalt = String(jpeg)
        versucht += inhalt
        fehler(inhalt)?.let { throw it }
        Umgebung.bildOhneServer(inhalt)
    }
    private val db get() = behaelter.datenbank(sammlung)
    private val rohbilder get() = Rohbilder(behaelter.dateien(sammlung), uhr)

    @Before
    fun richteEin() {
        context.getSharedPreferences("einstellungen", Context.MODE_PRIVATE).edit()
            .putString("sammlung", VertragJson.encodeToString(Sammlung.serializer(), Sammlung(sammlung, "Probe", "aufloesen")))
            .commit()
        runBlocking {
            db.schreibeLang(
                Ablage.INFO,
                """{"backend":"lokal","version":"0.1.0","api":"v1","mindestversion_app":"0.1.0","faehigkeiten":[],
                "sammlung":{"kennung":"$sammlung","name":"Probe","zweck":"aufloesen"},"stand":null,
                "datenbestand":"00000000-0000-4000-8000-0000000000d1","letzte_aenderung":0,"letzte_rueckmeldung":0,
                "grenzen":{"bild_bytes":5000000,"bild_pixel":16000000,"bilder_je_aufnahme":200,"json_bytes":1000000}}""",
            )
        }
    }

    @After fun ende() = db.close()

    private fun merke(inhalt: String, art: String = "kasten"): String = runBlocking {
        uhr.vergehe(1_000)
        val speicher = behaelter.speicher(sammlung)
        val ziel = if (art == "regalfoto") null else speicher.zuletztBegonnene(rohbilder, art, Standort("K03"), null)
        speicher.merkeRohbild(rohbilder, inhalt.toByteArray(), 0, art, Standort("K03"), null, null, ziel)
    }

    private fun verarbeite() = runBlocking { behaelter.verarbeiteRohbilder() }

    private fun liste() = behaelter.rohbilder(sammlung).liste()

    private fun aufnahmen() = runBlocking { db.zugriff().aufnahmen() }

    private fun inhalte() = runBlocking {
        aufnahmen().flatMap { db.zugriff().bilder(it.id) }.map { File(it.datei!!).readText().drop(2).dropLast(2) }
    }

    @Test
    fun speichermangelIstKeinAbsturzUndNachDreiVersuchenWartetDasFotoAufEinenMenschen() {
        fehler = { OutOfMemoryError("zu groß") }
        val bild = merke("groß", "regalfoto")
        repeat(5) { verarbeite() }
        assertEquals("nach drei Versuchen ist Schluss", 3, versucht.size)
        val offen = liste().single()
        assertEquals(bild to false, offen.bild to offen.lesbar)
        behaelter.dateien(sammlung).raeume(emptySet(), System.currentTimeMillis() + 60_000)
        assertTrue("nie von selbst gelöscht", behaelter.dateien(sammlung).rohbild(bild).exists())

        fehler = { null }
        behaelter.rohbilder(sammlung).nochEinmal(bild)
        verarbeite()
        assertEquals(listOf("groß"), inhalte())
        assertEquals(emptyList<Any>(), liste())
    }

    @Test
    fun einVersuchZaehltAuchWennDerProzessDabeiStirbt() {
        // Ein Fehler, den niemand abfängt, steht für den Tod des Prozesses.
        fehler = { StackOverflowError() }
        merke("x", "regalfoto")
        repeat(5) { runCatching { verarbeite() } }
        assertEquals(3, versucht.size)
    }

    @Test
    fun einUnlesbarerAuftragWirdGezeigtUndNurAufWunschGeloescht() {
        val dateien = behaelter.dateien(sammlung)
        dateien.schreibe(dateien.rohbild("kaputt"), "foto".toByteArray())
        dateien.schreibe(dateien.auftrag("kaputt"), "{halb".toByteArray())
        verarbeite()
        val offen = liste().single()
        assertEquals(Triple("kaputt", null, false), Triple(offen.bild, offen.auftrag, offen.lesbar))
        assertTrue(dateien.rohbild("kaputt").exists() && dateien.auftrag("kaputt").exists())
        behaelter.rohbilder(sammlung).verwerfe("kaputt")
        assertEquals(emptyList<Any>(), liste())
        assertEquals(false, dateien.rohbild("kaputt").exists())
    }

    /** Die Reihenfolge im Kasten sagt, was auf welchem Boden steht. */
    @Test
    fun imKastenWartenDieFolgendenBisDasFruehereDurchIst() {
        fehler = { if (it == "eins") IllegalStateException() else null }
        merke("eins")
        merke("zwei")
        verarbeite()
        assertEquals(emptyList<String>(), inhalte())
        fehler = { null }
        verarbeite()
        assertEquals(listOf("eins", "zwei"), inhalte())
    }

    @Test
    fun einRegalfotoHaeltKeinAnderesAuf() {
        fehler = { if (it == "eins") IllegalStateException() else null }
        merke("eins", "regalfoto")
        merke("zwei", "regalfoto")
        verarbeite()
        assertEquals(listOf("zwei"), inhalte())
    }

    @Test
    fun verwerfenDesKastensNimmtWartendeRohbilderMit() {
        merke("eins")
        verarbeite()
        fehler = { IllegalStateException() }
        merke("zwei")
        verarbeite()
        runBlocking { behaelter.verwerfe(sammlung, aufnahmen().single().id) }
        fehler = { null }
        verarbeite()
        assertEquals("kein Kasten entsteht neu", emptyList<Any>(), aufnahmen())
        assertEquals(emptyList<Any>(), liste())
    }

    /** TN10: Das Zeichen liegt im selben Schreibvorgang wie das Rohbild. */
    @Test
    fun dasBodenzeichenIstTeilDesAuftrags() {
        merke("eins")
        verarbeite()
        runBlocking { behaelter.speicher(sammlung).naechsterBoden(aufnahmen().single().id) }
        merke("zwei")
        merke("drei")
        assertEquals(listOf(true, false), rohbilder.offene().map { it.naechsterBoden })
    }

    @Test
    fun einVerworfenesMarkiertesRohbildGibtSeinZeichenWeiter() {
        merke("eins")
        verarbeite()
        val kasten = aufnahmen().single().id
        runBlocking { behaelter.speicher(sammlung).naechsterBoden(kasten) }
        fehler = { if (it == "zwei") IllegalStateException() else null }
        val zwei = merke("zwei")
        merke("drei")
        verarbeite()
        runBlocking { behaelter.verwerfeRohbild(sammlung, zwei) }
        verarbeite()
        assertEquals(listOf("eins", "drei"), inhalte())
        val drei = runBlocking { db.zugriff().bilder(kasten) }.last().id
        assertEquals(kasten, runBlocking { db.zugriff().lies(Ablage.BODEN + drei) })
    }

    /** ziel wie auf der Seite gewählt: null beginnt ein neues Buch. */
    private fun merkeSeite(
        inhalt: String,
        seite: String = "vorderseite",
        ort: Standort = Standort("K03", "B2"),
        ziel: String? = null,
    ) = runBlocking {
        uhr.vergehe(1_000)
        behaelter.speicher(sammlung)
            .merkeRohbild(rohbilder, inhalt.toByteArray(), 0, "buch", ort, seite, null, ziel)
    }

    private fun merkeKasten(inhalt: String, kasten: String) = runBlocking {
        uhr.vergehe(1_000)
        val speicher = behaelter.speicher(sammlung)
        val ziel = speicher.zuletztBegonnene(rohbilder, "kasten", Standort(kasten), null)
        speicher.merkeRohbild(rohbilder, inhalt.toByteArray(), 0, "kasten", Standort(kasten), null, null, ziel)
    }

    private fun zielVon(bild: String) = liste().single { it.bild == bild }.auftrag!!.aufnahme

    /** Die Fotos je Aufnahme, die Aufnahmen in der Reihenfolge, in der sie entstanden sind. */
    private fun jeAufnahme() = runBlocking {
        aufnahmen().map { a ->
            db.zugriff().bilder(a.id).map { File(it.datei!!).readText().drop(2).dropLast(2) }
        }
    }

    private fun klemmt(vararg inhalte: String) {
        fehler = { if (it in inhalte) IllegalStateException() else null }
    }

    /** B2: Ein nachgeholtes altes Foto ersetzt kein neueres, auch nicht nach verstellter Uhr. */
    @Test
    fun einNachgeholtesAltesFotoErsetztKeinNeueres() {
        klemmt("alt")
        val buch = zielVon(merkeSeite("alt"))
        verarbeite()
        uhr.vorlauf = -3_600_000
        merkeSeite("neu", ziel = buch)
        verarbeite()
        klemmt()
        verarbeite()
        assertEquals(listOf(listOf("neu")), jeAufnahme())
        assertEquals(emptyList<Any>(), liste())
        val dateien = behaelter.dateien(sammlung)
        val ordner = dateien.original("x").parentFile!!
        assertEquals("vom alten bleibt keine Datei", 1, ordner.listFiles()!!.size)
    }

    /** B3 */
    @Test
    fun einWartendesFotoVonK03NimmtK04NichtMit() {
        klemmt("k03")
        merkeKasten("k03", "K03")
        verarbeite()
        merkeKasten("k04", "K04")
        verarbeite()
        assertEquals("K04 wartet nicht auf K03", listOf(listOf("k04")), jeAufnahme())
        klemmt()
        verarbeite()
        assertEquals(listOf(listOf("k04"), listOf("k03")).toSet(), jeAufnahme().toSet())
        // Das Nachgeholte ist älter: Weiter geht es mit dem zuletzt begonnenen Kasten.
        merkeKasten("k04 weiter", "K04")
        verarbeite()
        assertEquals(setOf(listOf("k04", "k04 weiter"), listOf("k03")), jeAufnahme().toSet())
    }

    @Test
    fun verwerfenDesKastensLaesstDasWartendeFotoDesAnderen() {
        klemmt("k03")
        merkeKasten("k03", "K03")
        verarbeite()
        merkeKasten("k04", "K04")
        verarbeite()
        val k04 = aufnahmen().single { it.standort.contains("K04") }.id
        runBlocking { behaelter.verwerfe(sammlung, k04) }
        assertEquals(1, liste().size)
        klemmt()
        verarbeite()
        assertEquals(listOf(listOf("k03")), jeAufnahme())
    }

    @Test
    fun einWartendesFotoVonBuchALandetNichtInBuchB() {
        klemmt("a")
        merkeSeite("a", ort = Standort("K03", "B1"))
        verarbeite()
        merkeSeite("b", ort = Standort("K03", "B2"))
        verarbeite()
        klemmt()
        verarbeite()
        assertEquals(setOf(listOf("a"), listOf("b")), jeAufnahme().toSet())
        val b = aufnahmen().single { it.standort.contains("B2") }.id
        merkeSeite("b hinten", "rueckseite", Standort("K03", "B2"), b)
        verarbeite()
        assertEquals(setOf(listOf("a"), listOf("b", "b hinten")), jeAufnahme().toSet())
    }

    /** Selbst wenn Buch A schon abgeschlossen ist, bevor sein letztes Foto eingetragen wird. */
    @Test
    fun einNachzueglerNachDemAbschlussBekommtEineEigeneAufnahme() {
        merkeSeite("a1")
        verarbeite()
        val a = aufnahmen().single().id
        klemmt("a2")
        merkeSeite("a2", "rueckseite", ziel = a)
        verarbeite()
        runBlocking { behaelter.speicher(sammlung).schliesse(a) }
        merkeSeite("b1")
        verarbeite()
        klemmt()
        verarbeite()
        assertEquals(setOf(listOf("a1"), listOf("a2"), listOf("b1")), jeAufnahme().toSet())
        assertEquals("nur B ist offen", 1, aufnahmen().count { it.abgeschlossen == null })
    }
}
