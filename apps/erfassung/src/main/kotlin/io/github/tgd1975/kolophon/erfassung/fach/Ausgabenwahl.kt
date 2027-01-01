package io.github.tgd1975.kolophon.erfassung.fach

import io.github.tgd1975.kolophon.api.Kandidat

/** Die Wörter, die der Vertrag für den Einband nennt. */
val EINBAENDE = setOf("gebunden", "broschiert")

/**
 * Worin sich die möglichen Ausgaben unterscheiden. Fehlt eine Angabe nur bei einigen, zählt auch das:
 * Was die anderen nennen, hilft trotzdem beim Erkennen.
 */
data class Unterschiede(
    val titel: Boolean,
    val autoren: Boolean,
    val sprache: Boolean,
    val quelle: Boolean,
    val einband: Boolean,
    val seiten: Boolean,
    val hoehe: Boolean,
    val auflage: Boolean,
)

fun unterschiede(kandidaten: List<Kandidat>): Unterschiede {
    fun verschieden(angabe: (Kandidat) -> Any?) = kandidaten.map(angabe).distinct().size > 1
    return Unterschiede(
        titel = verschieden { it.titel },
        autoren = verschieden { it.autoren },
        sprache = verschieden { it.sprache },
        quelle = verschieden { it.quelle },
        einband = verschieden { k -> k.einband?.takeIf { it in EINBAENDE } },
        seiten = verschieden { it.seiten },
        hoehe = verschieden { it.hoehe_cm },
        auflage = verschieden { it.auflage },
    )
}
