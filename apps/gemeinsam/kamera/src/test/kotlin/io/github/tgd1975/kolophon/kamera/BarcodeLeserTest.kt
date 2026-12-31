package io.github.tgd1975.kolophon.kamera

import com.google.zxing.BarcodeFormat
import com.google.zxing.MultiFormatWriter
import com.google.zxing.common.BitMatrix
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Test

/** Die Codes werden hier erzeugt und als Helligkeitswerte gelesen. */
class BarcodeLeserTest {
    private fun hell(matrix: BitMatrix) = ByteArray(matrix.width * matrix.height) { i ->
        if (matrix[i % matrix.width, i / matrix.width]) 0 else 0xFF.toByte()
    }

    private fun erzeuge(text: String, format: BarcodeFormat, breite: Int, hoehe: Int) =
        MultiFormatWriter().encode(text, format, breite, hoehe)

    @Test
    fun liestDasQrEtikett() {
        val m = erzeuge("sammlung-a/K03/B2", BarcodeFormat.QR_CODE, 320, 320)
        assertEquals("sammlung-a/K03/B2", BarcodeLeser(Codeart.QR).lese(hell(m), m.width, m.height))
    }

    @Test
    fun liestDenStrichcodeAuchHochkant() {
        val m = erzeuge("9783000000010", BarcodeFormat.EAN_13, 400, 160)
        val quer = hell(m)
        val leser = BarcodeLeser(Codeart.STRICHCODE)
        assertEquals("9783000000010", leser.lese(quer, m.width, m.height))
        val hoch = ByteArray(quer.size) { i ->
            val x = i % m.height
            val y = i / m.height
            quer[(m.height - 1 - x) * m.width + y]
        }
        assertEquals("9783000000010", leser.lese(hoch, m.height, m.width))
    }

    @Test
    fun leeresBildUndFalscheArtGebenNichts() {
        assertNull(BarcodeLeser(Codeart.QR).lese(ByteArray(100 * 100) { 0x7F }, 100, 100))
        val m = erzeuge("9783000000010", BarcodeFormat.EAN_13, 400, 160)
        assertNull(BarcodeLeser(Codeart.QR).lese(hell(m), m.width, m.height))
    }
}
