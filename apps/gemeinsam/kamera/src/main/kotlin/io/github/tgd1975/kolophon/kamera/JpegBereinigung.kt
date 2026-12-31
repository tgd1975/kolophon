package io.github.tgd1975.kolophon.kamera

import java.io.ByteArrayOutputStream

object JpegBereinigung {
    private const val START = 0xD8
    private const val ENDE = 0xD9
    private const val BILDDATEN = 0xDA
    private const val KOMMENTAR = 0xFE
    private val APPLIKATION = 0xE0..0xEF
    private val OHNE_LAENGE = 0xD0..0xD7

    /**
     * Entfernt alle Metadaten (EXIF mit Ortsdaten, XMP, IPTC, Kommentare) und alles nach dem
     * Bildende. Es bleiben nur JFIF, das Farbprofil und die Adobe-Angabe zum Farbraum.
     */
    fun bereinige(jpeg: ByteArray): ByteArray {
        require(jpeg.size > 3 && jpeg.byte(0) == 0xFF && jpeg.byte(1) == START) { "Kein JPEG" }
        val aus = ByteArrayOutputStream(jpeg.size)
        aus.write(jpeg, 0, 2)
        var i = 2
        while (true) {
            require(i + 1 < jpeg.size && jpeg.byte(i) == 0xFF) { "JPEG ist unvollständig" }
            val marke = jpeg.byte(i + 1)
            if (marke == 0xFF) {
                i++
                continue
            }
            if (marke == ENDE) {
                aus.write(jpeg, i, 2)
                return aus.toByteArray()
            }
            if (marke == 0x01 || marke in OHNE_LAENGE) {
                aus.write(jpeg, i, 2)
                i += 2
                continue
            }
            require(i + 3 < jpeg.size) { "JPEG ist unvollständig" }
            val laenge = (jpeg.byte(i + 2) shl 8) or jpeg.byte(i + 3)
            var ende = i + 2 + laenge
            require(laenge >= 2 && ende <= jpeg.size) { "JPEG ist unvollständig" }
            if (marke == BILDDATEN) {
                ende = naechsteMarke(jpeg, ende)
            }
            if (bleibt(jpeg, i, marke)) aus.write(jpeg, i, ende - i)
            i = ende
        }
    }

    /** Sucht hinter den Bilddaten die nächste Marke; FF00 und Wiederanlauf gehören zu den Daten. */
    private fun naechsteMarke(jpeg: ByteArray, ab: Int): Int {
        var i = ab
        while (i + 1 < jpeg.size) {
            if (jpeg.byte(i) == 0xFF) {
                val folgt = jpeg.byte(i + 1)
                if (folgt != 0x00 && folgt != 0xFF && folgt !in OHNE_LAENGE) return i
            }
            i++
        }
        throw IllegalArgumentException("JPEG ohne Ende")
    }

    private fun bleibt(jpeg: ByteArray, stelle: Int, marke: Int): Boolean {
        fun beginntMit(kennung: String) = kennung.indices.all { n ->
            stelle + 4 + n < jpeg.size && jpeg.byte(stelle + 4 + n) == kennung[n].code
        }
        return when {
            marke == KOMMENTAR -> false
            marke !in APPLIKATION -> true
            marke == 0xE0 -> beginntMit("JFIF\u0000")
            marke == 0xE2 -> beginntMit("ICC_PROFILE\u0000")
            marke == 0xEE -> beginntMit("Adobe")
            else -> false
        }
    }

    private fun ByteArray.byte(stelle: Int) = this[stelle].toInt() and 0xFF
}
