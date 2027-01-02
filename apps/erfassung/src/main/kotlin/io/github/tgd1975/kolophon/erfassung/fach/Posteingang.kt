package io.github.tgd1975.kolophon.erfassung.fach

import io.github.tgd1975.kolophon.api.BodenMeldung
import io.github.tgd1975.kolophon.api.FotoMeldung
import io.github.tgd1975.kolophon.api.KastenMeldung
import io.github.tgd1975.kolophon.api.VertragJson
import io.github.tgd1975.kolophon.api.VormerkungsMeldung
import io.github.tgd1975.kolophon.erfassung.daten.EintragZeile
import io.github.tgd1975.kolophon.erfassung.daten.Quelle
import kotlinx.serialization.DeserializationStrategy

/** Der Posteingang, nach Dringlichkeit: zuerst, was nur vor Ort geht. */
data class Posteingang(
    /** Fehlgeschlagene Fotos und Kästen mit Lücken. */
    val fehlgeschlagen: List<FotoMeldung> = emptyList(),
    val luecken: List<KastenMeldung> = emptyList(),
    /** Offene Fragen. */
    val vormerkungen: List<VormerkungsMeldung> = emptyList(),
    val unsicher: List<Buch> = emptyList(),
    val kaesten: List<KastenMeldung> = emptyList(),
    val boeden: List<BodenMeldung> = emptyList(),
    val wartend: List<FotoMeldung> = emptyList(),
    val erkannt: List<Buch> = emptyList(),
) {
    val leer: Boolean get() = this == Posteingang()

    companion object {
        fun aus(eintraege: List<EintragZeile>, buecher: Map<String, Buch>): Posteingang {
            val meldungen = eintraege.filter { it.quelle == Quelle.RUECKMELDUNG }.sortedByDescending { it.nummer }
            fun <T> lies(art: String, leser: DeserializationStrategy<T>): List<T> = meldungen
                .filter { it.art == art }
                .mapNotNull { runCatching { VertragJson.decodeFromString(leser, it.daten) }.getOrNull() }

            val fotos = lies("foto", FotoMeldung.serializer())
            val (luecken, kaesten) = lies("kasten", KastenMeldung.serializer()).partition { it.luecken.isNotEmpty() }
            val (erkannt, unsicher) = buecher.values.filter { it.status != "abgegeben" }.sortedWith(nachStandort)
                .partition {
                    (it.bestaetigt || it.erkennung == "sicher") && !it.unentschieden && !it.ausgabeOffen
                }
            return Posteingang(
                fehlgeschlagen = fotos.filter { it.stand == "fehlgeschlagen" },
                luecken = luecken,
                vormerkungen = lies("vormerkung", VormerkungsMeldung.serializer()),
                unsicher = unsicher,
                kaesten = kaesten,
                boeden = lies("boden", BodenMeldung.serializer()).sortedWith(compareBy({ it.kasten }, { it.boden })),
                wartend = fotos.filter { it.stand == "wartet" },
                erkannt = erkannt,
            )
        }
    }
}
