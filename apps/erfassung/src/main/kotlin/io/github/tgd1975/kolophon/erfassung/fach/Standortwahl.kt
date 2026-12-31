package io.github.tgd1975.kolophon.erfassung.fach

import io.github.tgd1975.kolophon.api.Etikett
import io.github.tgd1975.kolophon.api.Standort

/** Was ein gescannter QR-Code für den Standort bedeutet. */
sealed interface Scan {
    data object KeinEtikett : Scan

    /** Passt zur aktiven Sammlung und gilt sofort. */
    data class Passt(val standort: Standort) : Scan

    /** Gehört zu einer anderen Sammlung: Erst fragen. */
    data class AndereSammlung(val sammlung: String, val standort: Standort) : Scan
}

fun deute(text: String, aktiveSammlung: String?): Scan {
    val etikett = Etikett.lese(text) ?: return Scan.KeinEtikett
    val standort = Standort(etikett.kasten, etikett.boden)
    return if (etikett.sammlung == aktiveSammlung) {
        Scan.Passt(standort)
    } else {
        Scan.AndereSammlung(etikett.sammlung, standort)
    }
}
