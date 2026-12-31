package io.github.tgd1975.kolophon.erfassung.fach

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
