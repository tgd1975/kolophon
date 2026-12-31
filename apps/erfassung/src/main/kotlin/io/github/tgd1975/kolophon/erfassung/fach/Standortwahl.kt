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

/** Der Stand beim Scannen. Ein fremdes Etikett ändert nichts, bevor jemand zustimmt. */
data class Suche(
    val frage: Scan.AndereSammlung? = null,
    /** Der Code hinter der offenen Frage. */
    val gefragt: String? = null,
    /** Abgelehnt: Solange die Kamera ihn noch sieht, wird nicht erneut gefragt. */
    val abgelehnt: String? = null,
    val unbekannt: Boolean = false,
    /** Gesetzt, sobald ein Standort gilt. */
    val gewaehlt: Standort? = null,
) {
    fun lies(text: String, aktiveSammlung: String?): Suche {
        if (frage != null || gewaehlt != null || text == abgelehnt) return this
        return when (val scan = deute(text, aktiveSammlung)) {
            is Scan.Passt -> copy(gewaehlt = scan.standort, abgelehnt = null, unbekannt = false)
            is Scan.AndereSammlung -> copy(frage = scan, gefragt = text, abgelehnt = null, unbekannt = false)
            Scan.KeinEtikett -> copy(abgelehnt = null, unbekannt = true)
        }
    }

    fun stimmeZu(): Suche = copy(frage = null, gewaehlt = frage?.standort)

    fun lehneAb(): Suche = copy(frage = null, abgelehnt = gefragt)
}
