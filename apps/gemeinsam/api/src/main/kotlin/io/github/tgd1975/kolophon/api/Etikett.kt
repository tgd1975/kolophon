package io.github.tgd1975.kolophon.api

/** Inhalt eines QR-Etiketts: sammlung/kasten oder sammlung/kasten/boden. */
data class Etikett(val sammlung: String, val kasten: String, val boden: String?) {
    companion object {
        fun lese(text: String): Etikett? {
            val teile = text.trim().split('/')
            if (teile.size !in 2..3) return null
            val (sammlung, kasten) = teile
            val boden = teile.getOrNull(2)
            if (!Werte.SAMMLUNG.matches(sammlung) || !Werte.CODE.matches(kasten)) return null
            if (boden != null && !Werte.CODE.matches(boden)) return null
            return Etikett(sammlung, kasten, boden)
        }
    }
}
