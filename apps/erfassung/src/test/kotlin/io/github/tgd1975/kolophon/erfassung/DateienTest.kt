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
}
