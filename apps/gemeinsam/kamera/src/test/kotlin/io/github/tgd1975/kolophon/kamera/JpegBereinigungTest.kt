package io.github.tgd1975.kolophon.kamera

import org.junit.Assert.assertArrayEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertThrows
import org.junit.Assert.assertTrue
import org.junit.Test

/** Die Bilder entstehen hier aus einzelnen Segmenten. */
class JpegBereinigungTest {
    private fun segment(marke: Int, inhalt: String): ByteArray {
        val bytes = inhalt.toByteArray(Charsets.ISO_8859_1)
        val laenge = bytes.size + 2
        return byteArrayOf(0xFF.toByte(), marke.toByte(), (laenge shr 8).toByte(), laenge.toByte()) + bytes
    }

    private val soi = byteArrayOf(0xFF.toByte(), 0xD8.toByte())
    private val eoi = byteArrayOf(0xFF.toByte(), 0xD9.toByte())
    private val jfif = segment(0xE0, "JFIF\u0000\u0001\u0002")
    private val icc = segment(0xE2, "ICC_PROFILE\u0000farbe")
    private val tabelle = segment(0xDB, "quantisierung")
    private val bilddaten = segment(0xDA, "kopf") +
        byteArrayOf(1, 2, 0xFF.toByte(), 0, 3, 0xFF.toByte(), 0xD0.toByte(), 4)

    private fun ByteArray.enthaelt(text: String) = String(this, Charsets.ISO_8859_1).contains(text)

    @Test
    fun ortsdatenUndAlleAnderenMetadatenVerschwinden() {
        val bild = soi + jfif +
            segment(0xE1, "Exif\u0000\u0000GPSLatitude") +
            segment(0xE1, "http://ns.adobe.com/xap/1.0/\u0000<exif:GPSLatitude/>") +
            segment(0xE2, "MPF\u0000zweites bild") +
            segment(0xED, "Photoshop 3.0\u0000Ort") +
            segment(0xFE, "Kommentar mit Ort") +
            icc + tabelle + bilddaten + eoi +
            "Anhang mit GPSLongitude".toByteArray()
        val sauber = JpegBereinigung.bereinige(bild)
        assertArrayEquals(soi + jfif + icc + tabelle + bilddaten + eoi, sauber)
        assertFalse(sauber.enthaelt("GPS"))
        assertFalse(sauber.enthaelt("Exif"))
    }

    @Test
    fun einSauberesBildBleibtGleich() {
        val bild = soi + jfif + tabelle + bilddaten + bilddaten + eoi
        assertArrayEquals(bild, JpegBereinigung.bereinige(bild))
    }

    @Test
    fun keinJpegWirdAbgewiesen() {
        for (bild in listOf(ByteArray(0), "PNG".toByteArray(), soi, soi + segment(0xE1, "Exif").copyOf(5))) {
            val fehler = assertThrows(IllegalArgumentException::class.java) { JpegBereinigung.bereinige(bild) }
            assertTrue(fehler.message!!.isNotEmpty())
        }
    }
}
