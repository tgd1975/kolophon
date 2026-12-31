package io.github.tgd1975.kolophon.kamera

import android.graphics.Bitmap
import android.graphics.BitmapFactory
import android.graphics.Color
import android.graphics.Matrix
import java.io.ByteArrayOutputStream
import kotlin.math.max
import kotlin.math.sqrt

/** Höchstwerte für ein Bild, aus info.grenzen. */
data class Bildgrenzen(val bytes: Long, val pixel: Long)

class FertigesBild(val jpeg: ByteArray, val vorschau: ByteArray, val guete: Bildguete)

/** Macht aus dem Bild der Kamera eines ohne Metadaten, richtig gedreht und innerhalb der Grenzen. */
object Bildaufbereitung {
    private const val VORSCHAUKANTE = 1600

    fun bereite(jpeg: ByteArray, drehung: Int, grenzen: Bildgrenzen): FertigesBild {
        var bild = requireNotNull(BitmapFactory.decodeByteArray(jpeg, 0, jpeg.size)) { "Kein lesbares Bild" }
        bild = dreheUndVerkleinere(bild, drehung, grenzen.pixel)
        var guete = 95
        var fertig = komprimiere(bild, guete)
        // Zu groß: erst etwas stärker komprimieren, dann verkleinern.
        while (fertig.size > grenzen.bytes) {
            if (guete > 80) {
                guete -= 5
            } else {
                require(bild.width > 64 && bild.height > 64) { "Grenze für Bilder ist zu klein" }
                bild = Bitmap.createScaledBitmap(bild, bild.width * 4 / 5, bild.height * 4 / 5, true)
            }
            fertig = komprimiere(bild, guete)
        }
        val messbild = passendZu(bild, Bildguete.MESSKANTE)
        val farben = IntArray(messbild.width * messbild.height)
        messbild.getPixels(farben, 0, messbild.width, 0, 0, messbild.width, messbild.height)
        for (i in farben.indices) {
            val f = farben[i]
            farben[i] = (Color.red(f) * 299 + Color.green(f) * 587 + Color.blue(f) * 114) / 1000
        }
        return FertigesBild(
            fertig,
            komprimiere(passendZu(bild, VORSCHAUKANTE), 80),
            Bildguete.messe(farben, messbild.width, messbild.height),
        )
    }

    private fun dreheUndVerkleinere(bild: Bitmap, drehung: Int, pixel: Long): Bitmap {
        val faktor = sqrt(pixel.toDouble() / (bild.width.toLong() * bild.height)).coerceAtMost(1.0).toFloat()
        if (drehung % 360 == 0 && faktor >= 1f) return bild
        // Abgerundete Zielmaße bleiben sicher unter der Grenze.
        val breite = (bild.width * faktor).toInt().coerceAtLeast(1)
        val hoehe = (bild.height * faktor).toInt().coerceAtLeast(1)
        val klein = if (faktor < 1f) Bitmap.createScaledBitmap(bild, breite, hoehe, true) else bild
        if (drehung % 360 == 0) return klein
        val matrix = Matrix().apply { postRotate(drehung.toFloat()) }
        return Bitmap.createBitmap(klein, 0, 0, klein.width, klein.height, matrix, true)
    }

    private fun passendZu(bild: Bitmap, kante: Int): Bitmap {
        val laengste = max(bild.width, bild.height)
        if (laengste <= kante) return bild
        return Bitmap.createScaledBitmap(bild, bild.width * kante / laengste, bild.height * kante / laengste, true)
    }

    private fun komprimiere(bild: Bitmap, guete: Int): ByteArray {
        val aus = ByteArrayOutputStream()
        bild.compress(Bitmap.CompressFormat.JPEG, guete, aus)
        return JpegBereinigung.bereinige(aus.toByteArray())
    }
}
