package io.github.tgd1975.kolophon.api

object Isbn {
    /** 13-stellige ISBN mit richtiger Prüfziffer aus Barcode oder Eingabe, sonst null. */
    fun lese(eingabe: String): String? {
        val zeichen = eingabe.filterNot { it == '-' || it.isWhitespace() }.uppercase()
        return when (zeichen.length) {
            13 -> zeichen.takeIf { z ->
                z.all(Char::isAsciiZiffer) && (z.startsWith("978") || z.startsWith("979")) &&
                    pruefziffer13(z.take(12)) == z.last()
            }
            10 -> ausZehn(zeichen)
            else -> null
        }
    }

    private fun ausZehn(z: String): String? {
        if (!z.take(9).all(Char::isAsciiZiffer) || !(z.last().isAsciiZiffer() || z.last() == 'X')) return null
        val summe = z.indices.sumOf { i -> (10 - i) * if (z[i] == 'X') 10 else z[i] - '0' }
        if (summe % 11 != 0) return null
        val stamm = "978" + z.take(9)
        return stamm + pruefziffer13(stamm)
    }

    private fun pruefziffer13(stamm: String): Char {
        val summe = stamm.indices.sumOf { i -> (stamm[i] - '0') * if (i % 2 == 0) 1 else 3 }
        return '0' + (10 - summe % 10) % 10
    }
}

private fun Char.isAsciiZiffer() = this in '0'..'9'
