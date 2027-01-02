package io.github.tgd1975.kolophon.erfassung

import io.github.tgd1975.kolophon.api.test.Vertrag
import io.github.tgd1975.kolophon.erfassung.daten.EintragZeile
import io.github.tgd1975.kolophon.erfassung.daten.Quelle
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonElement
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.jsonArray
import kotlinx.serialization.json.jsonObject
import kotlinx.serialization.json.jsonPrimitive

/** Die Rückmeldungen aus contracts/ zu umgestellten Büchern, mit ihren Kennungen. */
object Umstellbeispiel {
    private fun id(n: Int) = "00000000-0000-4000-8000-%012d".format(n)

    /** Rücken passen. */
    val PASST = id(21)
    /** Vergleich unklar, beide Bilder da. */
    val UNKLAR = id(22)
    /** Vergleich unklar, das neue Bild fehlt. */
    val OHNE_BILD = id(23)
    val UMSTELLUNG_PASST = id(91)
    val UMSTELLUNG_UNKLAR = id(92)
    /** Zwei Kandidaten. */
    val FRAGE = id(81)
    /** Ein Kandidat, ohne Rückenbild. */
    val FRAGE_WOHNUNG = id(82)
    val KANDIDAT = id(25)
    val ZWEITER_KANDIDAT = id(26)

    val BILD_VORHER = "1".repeat(64)
    val BILD_NACHHER = "3".repeat(64)
    val BILD_SICHTUNG = "2".repeat(64)

    /** Auch der gelöschte Eintrag ist dabei, wie ihn der Server schickt. */
    val meldungen: List<JsonObject> =
        Json.parseToJsonElement(Vertrag.beispiel("api/Rueckmeldungen--umgestellt.json"))
            .jsonObject.getValue("eintraege").jsonArray.map { it.jsonObject }

    val zeilen: List<EintragZeile> = meldungen.filter { it.getValue("daten") is JsonObject }.map(::zeile)

    fun zeile(meldung: JsonObject): EintragZeile {
        fun text(name: String) = meldung.getValue(name).jsonPrimitive.content
        return EintragZeile(
            Quelle.RUECKMELDUNG, text("art"), text("kennung"), text("nummer").toLong(), text("zeitpunkt"),
            meldung.getValue("daten").toString(), false,
        )
    }

    /** Die Meldung zu einem Buch des Beispiels mit anderen Angaben. */
    fun meldung(kennung: String, vararg angaben: Pair<String, JsonElement>): JsonObject {
        val meldung = meldungen.single { it.getValue("kennung").jsonPrimitive.content == kennung }
        val daten = meldung.getValue("daten").jsonObject + angaben
        return JsonObject(meldung + ("daten" to JsonObject(daten)))
    }

    /** Ein weiteres Buch an einem Platz, das nie umgestellt wurde. */
    fun buch(n: Int, kasten: String, vorgemerkt: Boolean = false): JsonObject {
        val vorlage = meldung(PASST)
        val daten = vorlage.getValue("daten").jsonObject - "umgestellt" + mapOf(
            "exemplar" to JsonPrimitive(id(n)),
            "standort" to Json.parseToJsonElement("""{"kasten":"$kasten","boden":"B1"}"""),
            "vorgemerkt" to JsonPrimitive(vorgemerkt),
        )
        return JsonObject(
            vorlage + mapOf(
                "kennung" to JsonPrimitive(id(n)),
                "nummer" to JsonPrimitive(100 + n),
                "daten" to JsonObject(daten),
            ),
        )
    }
}
