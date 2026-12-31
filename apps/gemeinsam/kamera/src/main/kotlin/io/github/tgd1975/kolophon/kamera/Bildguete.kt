package io.github.tgd1975.kolophon.kamera

/** Schwellen für die Hinweise, aus config/. Ein Hinweis sperrt nie. */
data class Guetegrenzen(val zuDunkelUnter: Double, val unscharfUnter: Double)

enum class Gueteproblem { ZU_DUNKEL, UNSCHARF }

data class Bildguete(val helligkeit: Double, val schaerfe: Double) {
    fun probleme(grenzen: Guetegrenzen): List<Gueteproblem> = buildList {
        if (helligkeit < grenzen.zuDunkelUnter) add(Gueteproblem.ZU_DUNKEL)
        if (schaerfe < grenzen.unscharfUnter) add(Gueteproblem.UNSCHARF)
    }

    companion object {
        /** Kantenlänge, auf die das Bild vor dem Messen verkleinert wird; die Schwellen gelten dafür. */
        const val MESSKANTE = 1024

        /** helligkeit: Mittel 0 bis 255; schaerfe: Streuung des Laplace-Filters. */
        fun messe(grau: IntArray, breite: Int, hoehe: Int): Bildguete {
            require(breite > 2 && hoehe > 2 && grau.size >= breite * hoehe)
            var summe = 0L
            var filterSumme = 0.0
            var quadratSumme = 0.0
            for (i in 0 until breite * hoehe) summe += grau[i]
            for (y in 1 until hoehe - 1) {
                for (x in 1 until breite - 1) {
                    val i = y * breite + x
                    val wert = 4 * grau[i] - grau[i - 1] - grau[i + 1] - grau[i - breite] - grau[i + breite]
                    filterSumme += wert
                    quadratSumme += wert.toDouble() * wert
                }
            }
            val n = (breite - 2) * (hoehe - 2)
            val mittel = filterSumme / n
            return Bildguete(summe.toDouble() / (breite * hoehe), quadratSumme / n - mittel * mittel)
        }
    }
}
