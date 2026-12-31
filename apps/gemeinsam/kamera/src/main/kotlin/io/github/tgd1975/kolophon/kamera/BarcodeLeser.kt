package io.github.tgd1975.kolophon.kamera

import com.google.zxing.BarcodeFormat
import com.google.zxing.BinaryBitmap
import com.google.zxing.DecodeHintType
import com.google.zxing.MultiFormatReader
import com.google.zxing.PlanarYUVLuminanceSource
import com.google.zxing.ReaderException
import com.google.zxing.common.HybridBinarizer

enum class Codeart { QR, STRICHCODE }

/** Liest Codes aus den Helligkeitswerten eines Kamerabilds, ganz am Gerät. */
class BarcodeLeser(private val art: Codeart) {
    private val leser = MultiFormatReader().apply {
        val formate = when (art) {
            Codeart.QR -> listOf(BarcodeFormat.QR_CODE)
            Codeart.STRICHCODE -> listOf(BarcodeFormat.EAN_13, BarcodeFormat.EAN_8, BarcodeFormat.UPC_A)
        }
        setHints(mapOf(DecodeHintType.POSSIBLE_FORMATS to formate, DecodeHintType.TRY_HARDER to true))
    }

    fun lese(hell: ByteArray, breite: Int, hoehe: Int): String? {
        val quer = versuche(hell, breite, hoehe)
        // Ein Strichcode wird nur längs der Zeilen gefunden, darum auch um 90 Grad gedreht.
        if (quer != null || art == Codeart.QR) return quer
        val gedreht = ByteArray(breite * hoehe)
        for (y in 0 until hoehe) {
            for (x in 0 until breite) gedreht[x * hoehe + (hoehe - 1 - y)] = hell[y * breite + x]
        }
        return versuche(gedreht, hoehe, breite)
    }

    private fun versuche(hell: ByteArray, breite: Int, hoehe: Int): String? = try {
        val quelle = PlanarYUVLuminanceSource(hell, breite, hoehe, 0, 0, breite, hoehe, false)
        leser.decodeWithState(BinaryBitmap(HybridBinarizer(quelle))).text
    } catch (_: ReaderException) {
        null
    } finally {
        leser.reset()
    }
}
