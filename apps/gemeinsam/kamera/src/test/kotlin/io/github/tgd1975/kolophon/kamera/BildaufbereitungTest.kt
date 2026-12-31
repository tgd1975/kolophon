package io.github.tgd1975.kolophon.kamera

import android.graphics.Bitmap
import android.graphics.BitmapFactory
import android.graphics.Color
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.RobolectricTestRunner
import org.robolectric.annotation.Config
import org.robolectric.annotation.GraphicsMode
import java.io.ByteArrayOutputStream

@RunWith(RobolectricTestRunner::class)
@Config(sdk = [34])
@GraphicsMode(GraphicsMode.Mode.NATIVE)
class BildaufbereitungTest {
    private fun testbild(breite: Int, hoehe: Int): ByteArray {
        val pixel = IntArray(breite * hoehe) { i -> if ((i % breite / 8 + i / breite / 8) % 2 == 0) Color.BLACK else Color.WHITE }
        val bild = Bitmap.createBitmap(pixel, breite, hoehe, Bitmap.Config.ARGB_8888)
        return ByteArrayOutputStream().also { bild.compress(Bitmap.CompressFormat.JPEG, 95, it) }.toByteArray()
    }

    /** Setzt erfundene Ortsdaten hinter den Anfang, wie eine Kamera mit Standort. */
    private fun mitOrtsdaten(jpeg: ByteArray): ByteArray {
        val inhalt = "Exif\u0000\u0000GPSLatitude".toByteArray(Charsets.ISO_8859_1)
        val kopf = byteArrayOf(0xFF.toByte(), 0xE1.toByte(), 0, (inhalt.size + 2).toByte())
        return jpeg.copyOfRange(0, 2) + kopf + inhalt + jpeg.copyOfRange(2, jpeg.size)
    }

    private fun masse(jpeg: ByteArray) = BitmapFactory.decodeByteArray(jpeg, 0, jpeg.size)!!.let { it.width to it.height }

    private fun ByteArray.text() = String(this, Charsets.ISO_8859_1)

    /** SN1: Schon beim Entpacken verkleinern, aber nie unter die Zielgröße. */
    @Test
    fun grosseBilderWerdenGroeberEntpackt() {
        assertEquals(1, Bildaufbereitung.stichprobe(4000, 3000, 16_000_000))
        assertEquals(1, Bildaufbereitung.stichprobe(8000, 6000, 16_000_000))
        assertEquals(2, Bildaufbereitung.stichprobe(8000, 6000, 12_000_000))
        assertEquals(4, Bildaufbereitung.stichprobe(8000, 6000, 3_000_000))
        val fertig = Bildaufbereitung.bereite(testbild(1600, 1200), 90, Bildgrenzen(bytes = 1_000_000, pixel = 120_000))
        assertEquals("Zielgröße wie ohne Stichprobe", 300 to 400, masse(fertig.jpeg))
    }

    @Test
    fun ohneOrtsdatenUndAufrecht() {
        val fertig = Bildaufbereitung.bereite(
            mitOrtsdaten(testbild(320, 240)), drehung = 90, Bildgrenzen(bytes = 1_000_000, pixel = 1_000_000),
        )
        assertFalse(fertig.jpeg.text().contains("GPS"))
        assertFalse(fertig.vorschau.text().contains("GPS"))
        assertEquals(240 to 320, masse(fertig.jpeg))
    }

    @Test
    fun bleibtInnerhalbDerGrenzen() {
        val fertig = Bildaufbereitung.bereite(testbild(1200, 800), 0, Bildgrenzen(bytes = 40_000, pixel = 240_000))
        val (b, h) = masse(fertig.jpeg)
        assertTrue("$b x $h", b.toLong() * h <= 240_000)
        assertTrue("${fertig.jpeg.size}", fertig.jpeg.size <= 40_000)
        assertEquals(1.5, b.toDouble() / h, 0.02)
    }

    /** T14: Die Maße allein verraten die Richtung nicht; hier zählt, wohin der Fleck wandert. */
    @Test
    fun dasBildWirdImUhrzeigersinnGedreht() {
        val pixel = IntArray(320 * 240) { i -> if (i % 320 < 80 && i / 320 < 60) Color.BLACK else Color.WHITE }
        val fleckLinksOben = ByteArrayOutputStream().also {
            Bitmap.createBitmap(pixel, 320, 240, Bitmap.Config.ARGB_8888).compress(Bitmap.CompressFormat.JPEG, 95, it)
        }.toByteArray()
        val ecken = mapOf(0 to (20 to 20), 90 to (220 to 20), 180 to (300 to 220), 270 to (20 to 300))
        for ((drehung, ecke) in ecken) {
            val fertig = Bildaufbereitung.bereite(fleckLinksOben, drehung, Bildgrenzen(1_000_000, 1_000_000))
            val bild = BitmapFactory.decodeByteArray(fertig.jpeg, 0, fertig.jpeg.size)!!
            val dunkel = listOf(20 to 20, bild.width - 20 to 20, bild.width - 20 to bild.height - 20, 20 to bild.height - 20)
                .filter { (x, y) -> Color.red(bild.getPixel(x, y)) < 128 }
            assertEquals("bei $drehung Grad", listOf(ecke), dunkel)
        }
    }
}
