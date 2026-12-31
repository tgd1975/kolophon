package io.github.tgd1975.kolophon.erfassung.fach

import io.github.tgd1975.kolophon.api.FotoMeldung
import io.github.tgd1975.kolophon.api.VertragJson
import io.github.tgd1975.kolophon.erfassung.daten.AufnahmeZeile
import io.github.tgd1975.kolophon.erfassung.daten.BildZeile
import io.github.tgd1975.kolophon.erfassung.daten.EintragZeile
import io.github.tgd1975.kolophon.erfassung.daten.Quelle

/** gesperrt: noch zugeordnet, gehört aber aus dem Paket genommen. */
data class Paketinhalt(val paket: String, val buecher: List<Buch>, val gesperrt: List<Buch>)

/** In diesem Stand ist ein Buch nicht mehr da, um in ein Paket zu gehen. */
private val NICHT_IM_PAKET = setOf("abgegeben", "entnommen", "zurueckgehalten")

/** Die Pakete am Handy. ohne: was wegen einer eigenen Eingabe gerade in keinem Paket steht. */
fun pakete(buecher: Map<String, Buch>, ohne: Set<String>): List<Paketinhalt> =
    buecher.values.filter { it.paket != null }.sortedWith(nachStandort).groupBy { it.paket!! }.toSortedMap()
        .map { (paket, zugeordnet) ->
            Paketinhalt(
                paket,
                zugeordnet.filter { !it.vorgemerkt && it.exemplar !in ohne && it.status !in NICHT_IM_PAKET },
                zugeordnet.filter { it.vorgemerkt },
            )
        }.filter { it.buecher.isNotEmpty() || it.gesperrt.isNotEmpty() }

/**
 * Bücher mit einem abgeschlossenen Nachfoto, das der Server noch nicht verarbeitet hat; so lange
 * fehlen sie in den Paketen. Verarbeitet ist es, wenn er zu jedem Bild „verarbeitet“ oder
 * „fehlgeschlagen“ meldet. Dass sein Stand jünger ist, genügt nicht: Ein Foto kann über Läufe
 * warten. Ein Nachfoto, das er gar nicht nimmt, wartet auf den Menschen und versteckt nichts.
 */
fun mitNachfotoUnterwegs(
    aufnahmen: List<AufnahmeZeile>,
    bilder: List<BildZeile>,
    eintraege: List<EintragZeile>,
): Set<String> {
    val gemeldet = eintraege.filter { it.quelle == Quelle.RUECKMELDUNG && it.art == "foto" }
        .mapNotNull { runCatching { VertragJson.decodeFromString(FotoMeldung.serializer(), it.daten) }.getOrNull() }
        .filter { it.stand != "wartet" }
        .mapTo(mutableSetOf()) { it.bild }
    val offen = bilder.filter { it.id !in gemeldet }.mapTo(mutableSetOf()) { it.aufnahme }
    return aufnahmen.filter { it.abgeschlossen != null && !it.endgueltig && it.id in offen }
        .mapNotNullTo(mutableSetOf()) { it.exemplar }
}
