package io.github.tgd1975.kolophon.erfassung.fach

/** Wo man beim Abfahren eines Kastens gerade ist: der Boden von oben und seine Fotos. */
data class Bodenstand(val boden: Int, val fotos: Int)

/**
 * bilder sind die eingetragenen Fotos der Aufnahme in ihrer Reihenfolge, wechsel die Bilder, mit
 * denen ein Boden beginnt, auch die noch nicht eingetragenen; wartet: der Knopf ist gedrückt, das
 * Foto dazu fehlt noch.
 */
/** Ob ohne dieses Bild ein Boden kein Foto mehr hätte. Ohne ein einziges Zeichen gibt es nur einen. */
fun einzigesSeinesBodens(bilder: List<String>, wechsel: Set<String>, bild: String): Boolean {
    val stelle = bilder.indexOf(bild)
    if (stelle < 0 || bilder.size < 2) return false
    val beginnt = stelle == 0 || bild in wechsel
    val endet = stelle == bilder.lastIndex || bilder[stelle + 1] in wechsel
    return beginnt && endet
}

fun bodenstand(bilder: List<String>, wechsel: Set<String>, wartet: Boolean): Bodenstand {
    val boden = 1 + wechsel.size + if (wartet) 1 else 0
    if (wartet || !bilder.containsAll(wechsel)) return Bodenstand(boden, 0)
    return Bodenstand(boden, bilder.size - bilder.indexOfLast { it in wechsel }.coerceAtLeast(0))
}
