package io.github.tgd1975.kolophon.erfassung

import io.github.tgd1975.kolophon.erfassung.fach.Speicher
import io.github.tgd1975.kolophon.erfassung.daten.Zugriff
import io.github.tgd1975.kolophon.erfassung.daten.AufnahmeZeile
import io.github.tgd1975.kolophon.api.Standort
import io.github.tgd1975.kolophon.erfassung.fach.Rohbilder
import io.github.tgd1975.kolophon.kamera.FertigesBild
import kotlinx.coroutines.runBlocking
import org.junit.After
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertThrows
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.RobolectricTestRunner
import java.io.File

@RunWith(RobolectricTestRunner::class)
class RohbilderTest {
    private val u = Umgebung()
    private val roh = Rohbilder(u.dateien, u.uhr)

    @After fun ende() = u.ende()

    private fun merke(art: String = "regalfoto", standort: Standort = Standort("K03", "B2"), seite: String? = null) =
        runBlocking {
            val ziel = if (art == "regalfoto") null else u.speicher.zuletztBegonnene(roh, art, standort, null)
            u.speicher.merkeRohbild(roh, byteArrayOf(1, 2, 3), 90, art, standort, seite, null, ziel)
        }

    private fun verarbeite(bereite: (ByteArray, Int) -> FertigesBild = { _, _ -> u.bild() }) = runBlocking {
        for (auftrag in roh.offene()) roh.verarbeite(u.speicher, auftrag, bereite)
    }

    private fun aufnahmen() = runBlocking { u.zugriff.aufnahmen() }

    private fun bilder() = runBlocking { aufnahmen().flatMap { u.zugriff.bilder(it.id) } }

    @Test
    fun nachDemTodDesProzessesWirdAusDemRohbildEineFertigeAufnahme() {
        val bild = merke()
        u.neustartDerApp()
        var gesehen: Pair<List<Byte>, Int>? = null
        verarbeite { jpeg, drehung ->
            gesehen = jpeg.toList() to drehung
            u.bild()
        }
        assertEquals(listOf<Byte>(1, 2, 3) to 90, gesehen)
        assertNotNull("Regalfoto ist nie offen", aufnahmen().single().abgeschlossen)
        assertEquals(listOf(bild), bilder().map { it.id })
        assertEquals(emptyList<Any>(), roh.offene())
    }

    @Test
    fun scheitertDasVerkleinernBleibtDasRohbildUndNichtsHalbesEntsteht() {
        merke()
        assertThrows(IllegalStateException::class.java) { verarbeite { _, _ -> error("kein Speicher") } }
        assertEquals(emptyList<Any>(), aufnahmen())
        assertEquals(1, roh.offene().size)
        verarbeite()
        assertEquals(1, bilder().size)
    }

    @Test
    fun abbruchNachDemEintragenErgibtKeinZweitesBild() {
        val bild = merke()
        val ordner = u.dateien.auftrag(bild).parentFile!!
        val vorher = ordner.listFiles()!!.associate { it.name to it.readBytes() }
        verarbeite()
        // Als wäre die App gestorben, bevor das Rohbild gelöscht war.
        vorher.forEach { (name, inhalt) -> File(ordner, name).writeBytes(inhalt) }
        verarbeite()
        assertEquals(1, aufnahmen().size)
        assertEquals(1, bilder().size)
        assertEquals(emptyList<Any>(), roh.offene())
    }

    /** Regel aus contracts/README.md, „Aufnahme". */
    @Test
    fun kastenBilderSammelnSichInEinerOffenenAufnahmeOhneBodenUndPlatz() {
        merke("kasten", Standort("K03", "B2", reihe = 2, position = 7))
        u.uhr.vergehe(1_000)
        merke("kasten", Standort("K03", "B2"))
        verarbeite()
        val aufnahme = aufnahmen().single()
        assertEquals(null, aufnahme.abgeschlossen)
        assertEquals("""{"kasten":"K03","reihe":2}""", aufnahme.standort)
        assertEquals(2, bilder().size)
    }

    /** C1: Wird das erste Foto eingetragen, während das zweite zugeordnet wird, bleiben sie zusammen. */
    @Test
    fun eintragenWaehrendDesZuordnensTrenntNicht() {
        merke("kasten")
        var dazwischen = true
        val echt = u.zugriff
        val zugriff = object : Zugriff by echt {
            override suspend fun aufnahmen(): List<AufnahmeZeile> = echt.aufnahmen().also {
                if (dazwischen) {
                    dazwischen = false
                    roh.verarbeite(u.speicher, roh.offene().single()) { _, _ -> u.bild() }
                }
            }
        }
        val speicher = Speicher(u.db, u.dateien, u.uhr, "probe-a", u.geraet, zugriff)
        u.uhr.vergehe(1_000)
        runBlocking {
            // Wie die Seite: erst die Aufnahme wählen, dann das Foto ablegen.
            val ziel = speicher.zuletztBegonnene(roh, "kasten", Standort("K03"), null)
            speicher.merkeRohbild(roh, byteArrayOf(4), 0, "kasten", Standort("K03"), null, null, ziel)
        }
        verarbeite()
        assertEquals(1, aufnahmen().size)
        assertEquals(2, bilder().size)
    }

    /** C3: Eine zurückgestellte Uhr dreht die Reihenfolge der wartenden Fotos nicht um. */
    @Test
    fun wartendeFotosStehenNachDerLaufzeitNichtNachDerUhr() {
        val eins = merke("kasten")
        u.uhr.vergehe(1_000)
        u.uhr.vorlauf = -3_600_000
        val zwei = merke("kasten")
        assertEquals(listOf(eins, zwei), roh.offene().map { it.bild })
    }

    /** C3: Nach einem Neustart des Geräts ist die Laufzeit kleiner; zuerst zählt der Start. */
    @Test
    fun nachEinemNeustartStehenWartendeFotosInDerReihenfolgeDerStarts() {
        val eins = merke("kasten")
        u.uhr.neustart()
        u.uhr.vorlauf = -3_600_000
        val zwei = merke("kasten")
        assertEquals(listOf(eins, zwei), roh.offene().map { it.bild })
    }
}
