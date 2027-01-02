package io.github.tgd1975.kolophon.api

import kotlinx.serialization.Serializable
import kotlinx.serialization.json.JsonElement
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.add
import kotlinx.serialization.json.addJsonObject
import kotlinx.serialization.json.buildJsonObject
import kotlinx.serialization.json.put
import kotlinx.serialization.json.putJsonArray

/** Eine Änderung eines Menschen. Daraus wird das Ereignis des Vertrags. */
sealed interface Eingabe {
    val art: String
    fun daten(): JsonObject

    data class AusgabeBestaetigt(val exemplar: String, val ausgabe: String) : Eingabe {
        override val art = "ausgabe_bestaetigt"
        override fun daten(): JsonObject = buildJsonObject {
            put("exemplar", exemplar)
            put("ausgabe", ausgabe)
        }
    }

    data class AngabeKorrigiert(val exemplar: String, val feld: String, val wert: JsonElement) : Eingabe {
        override val art = "angabe_korrigiert"
        override fun daten(): JsonObject = buildJsonObject {
            put("exemplar", exemplar)
            put("feld", feld)
            put("wert", wert)
        }
    }

    data class IsbnGescannt(val isbn: String, val exemplar: String? = null, val standort: Standort? = null) : Eingabe {
        override val art = "isbn_gescannt"
        override fun daten(): JsonObject = buildJsonObject {
            put("isbn", isbn)
            exemplar?.let { put("exemplar", it) }
            standort?.let { put("standort", VertragJson.encodeToJsonElement(Standort.serializer(), it)) }
        }
    }

    /** ausgabe null: nur gesehen. */
    data class Gesehen(val exemplar: String, val ausgabe: String?)

    data class Freigegeben(val kasten: String, val boden: String?, val exemplare: List<Gesehen>) : Eingabe {
        override val art = "freigegeben"
        override fun daten(): JsonObject = buildJsonObject {
            put("kasten", kasten)
            put("boden", boden)
            putJsonArray("exemplare") {
                for (gesehen in exemplare) {
                    addJsonObject {
                        put("exemplar", gesehen.exemplar)
                        put("ausgabe", gesehen.ausgabe)
                    }
                }
            }
        }
    }

    data class Vorgemerkt(
        val exemplar: String? = null,
        val bild: String? = null,
        val punkt: Punkt? = null,
        val artDesWerts: String = "unbestimmt",
        val grund: String? = null,
    ) : Eingabe {
        override val art = "vorgemerkt"
        override fun daten(): JsonObject = buildJsonObject {
            exemplar?.let { put("exemplar", it) }
            bild?.let { put("bild", it) }
            punkt?.let { put("punkt", VertragJson.encodeToJsonElement(Punkt.serializer(), it)) }
            put("art_des_werts", artDesWerts)
            put("grund", grund)
        }
    }

    data class EntscheidungBesonders(
        val exemplar: String,
        val entscheidung: String,
        val arten: List<String>,
        val notiz: String? = null,
    ) : Eingabe {
        override val art = "entscheidung_besonders"
        override fun daten(): JsonObject = buildJsonObject {
            put("exemplar", exemplar)
            put("entscheidung", entscheidung)
            putJsonArray("arten") { arten.distinct().forEach { add(it) } }
            put("notiz", notiz)
        }
    }

    data class StatusGeaendert(val exemplar: String, val status: String) : Eingabe {
        override val art = "status_geaendert"
        override fun daten(): JsonObject = buildJsonObject {
            put("exemplar", exemplar)
            put("status", status)
        }
    }

    data class StandortGeaendert(val exemplar: String, val standort: Standort) : Eingabe {
        override val art = "standort_geaendert"
        override fun daten(): JsonObject = buildJsonObject {
            put("exemplar", exemplar)
            put("standort", VertragJson.encodeToJsonElement(Standort.serializer(), standort))
        }
    }

    data class AnkaufGemeldet(val exemplar: String, val angenommen: Boolean) : Eingabe {
        override val art = "ankauf_gemeldet"
        override fun daten(): JsonObject = buildJsonObject {
            put("exemplar", exemplar)
            put("angenommen", angenommen)
        }
    }

    /** Das als umgestellt gemeldete Buch sind zwei. */
    data class DochZweiBuecher(val umstellung: String) : Eingabe {
        override val art = "doch_zwei_buecher"
        override fun daten(): JsonObject = buildJsonObject { put("umstellung", umstellung) }
    }

    /** Antwort auf eine Umstellfrage; gemeint null: keines davon, ein eigenes Buch. */
    data class UmstellungGeklaert(val frage: String, val gemeint: String?) : Eingabe {
        override val art = "umstellung_geklaert"
        override fun daten(): JsonObject = buildJsonObject {
            put("frage", frage)
            put("gemeint", gemeint)
        }
    }

    /** paket null nimmt das Buch aus seinem Paket. */
    data class PaketZugeordnet(val exemplar: String, val paket: String?) : Eingabe {
        override val art = "paket_zugeordnet"
        override fun daten(): JsonObject = buildJsonObject {
            put("exemplar", exemplar)
            put("paket", paket)
        }
    }
}

@Serializable
data class Ereignis(
    val kennung: String,
    val geraet: String,
    val zeitpunkt: String,
    val sammlung: String,
    val art: String,
    val daten: JsonObject,
)

/** Freitext, wie ihn der Vertrag annimmt: ohne Rand, nie leer, begrenzt. */
fun bereinigt(text: String?, laenge: Int = Werte.TEXT_MAX): String? {
    var rest = text?.trim().orEmpty()
    if (rest.length > laenge) {
        // Kein Ersatzzeichenpaar durchschneiden.
        val ende = if (rest[laenge - 1].isHighSurrogate()) laenge - 1 else laenge
        rest = rest.substring(0, ende).trimEnd()
    }
    return rest.takeIf { it.isNotEmpty() }
}
