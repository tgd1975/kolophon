package io.github.tgd1975.kolophon.erfassung

import io.github.tgd1975.kolophon.api.test.Vertrag
import io.github.tgd1975.kolophon.erfassung.daten.EintragZeile
import io.github.tgd1975.kolophon.erfassung.daten.Quelle
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonObject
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

    val BILD_VORHER = "1".repeat(64)
    val BILD_NACHHER = "3".repeat(64)
    val BILD_SICHTUNG = "2".repeat(64)

    /** Auch der gelöschte Eintrag ist dabei, wie ihn der Server schickt. */
    val meldungen: List<JsonObject> =
        Json.parseToJsonElement(Vertrag.beispiel("api/Rueckmeldungen--umgestellt.json"))
            .jsonObject.getValue("eintraege").jsonArray.map { it.jsonObject }

    val zeilen: List<EintragZeile> = meldungen.filter { it.getValue("daten") is JsonObject }.map {
        fun text(name: String) = it.getValue(name).jsonPrimitive.content
        EintragZeile(
            Quelle.RUECKMELDUNG, text("art"), text("kennung"), text("nummer").toLong(), text("zeitpunkt"),
            it.getValue("daten").toString(), false,
        )
    }
}
