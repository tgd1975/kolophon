package io.github.tgd1975.kolophon.erfassung

import io.github.tgd1975.kolophon.erfassung.daten.Dateien
import org.junit.Assert.assertArrayEquals
import org.junit.Assert.assertEquals
import org.junit.Rule
import org.junit.Test
import org.junit.rules.TemporaryFolder
import java.util.concurrent.Callable
import java.util.concurrent.Executors

class DateienTest {
    @get:Rule
    val ordner = TemporaryFolder()

    /** Zwei Bücher mit demselben Rückenbild holen es gleichzeitig. */
    @Test
    fun gleichzeitigesSchreibenDerselbenDateiGelingtImmer() {
        val dateien = Dateien(ordner.root)
        val ziel = dateien.vomServer("a".repeat(64), "klein")
        val inhalt = ByteArray(4_096) { (it % 251).toByte() }
        val faeden = Executors.newFixedThreadPool(8)
        try {
            faeden.invokeAll(List(400) { Callable { dateien.schreibe(ziel, inhalt) } }).forEach { it.get() }
        } finally {
            faeden.shutdown()
        }
        assertArrayEquals(inhalt, ziel.readBytes())
        assertEquals("Keine halben Dateien bleiben liegen", listOf(ziel.name), ziel.parentFile!!.list()!!.toList())
    }

    /** SN4: Ein anderer Pfad zum selben Ordner darf nichts kosten. */
    @Test
    fun aufraeumenVergleichtDieNamenNichtDenPfad() {
        val dateien = Dateien(ordner.root)
        val bild = ordner.root.resolve("aufnahmen/abc.jpg").apply {
            parentFile!!.mkdirs()
            writeText("x")
            setLastModified(1_000)
        }
        dateien.raeume(setOf("/data/data/anderswo/aufnahmen/abc.jpg"), System.currentTimeMillis())
        assertEquals(true, bild.exists())
    }

    @Test
    fun verwaistesUndHalbesGehtAllesAndereBleibt() {
        val dateien = Dateien(ordner.root)
        fun datei(pfad: String, alt: Boolean = true) = ordner.root.resolve(pfad).apply {
            parentFile!!.mkdirs()
            writeText("x")
            if (alt) setLastModified(1_000)
        }
        val bleibt = listOf(
            datei("aufnahmen/bekannt.jpg"),
            datei("vorschau/bekannt.jpg"),
            datei("aufnahmen/eben-erst.jpg", alt = false),
            datei("roh/mit-auftrag.jpg"),
            datei("roh/mit-auftrag.json"),
            datei("server/abc-klein"),
            datei("server/halb1.tmp", alt = false),
        )
        val weg = listOf(
            datei("aufnahmen/verwaist.jpg"),
            datei("vorschau/verwaist.jpg"),
            datei("roh/ohne-auftrag.jpg"),
            datei("aufnahmen/halb2.tmp"),
            datei("server/halb3.tmp"),
            datei("roh/halb4.tmp"),
        )
        dateien.raeume(
            setOf(dateien.original("bekannt").path, dateien.vorschau("bekannt").path),
            vor = System.currentTimeMillis() - 3_600_000,
        )
        assertEquals(emptyList<String>(), weg.filter { it.exists() }.map { it.name })
        assertEquals(emptyList<String>(), bleibt.filterNot { it.exists() }.map { it.name })
    }
}
