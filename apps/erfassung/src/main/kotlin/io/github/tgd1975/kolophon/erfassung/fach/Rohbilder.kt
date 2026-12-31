package io.github.tgd1975.kolophon.erfassung.fach

import io.github.tgd1975.kolophon.api.Standort
import io.github.tgd1975.kolophon.erfassung.abgleich.Uhr
import io.github.tgd1975.kolophon.erfassung.daten.Dateien
import io.github.tgd1975.kolophon.kamera.FertigesBild
import kotlinx.serialization.Serializable
import kotlinx.serialization.json.Json
import java.util.UUID

/** Was zu einem Bild gehört, das die Kamera gerade geliefert hat. */
@Serializable
data class Auftrag(
    val bild: String,
    /** Kennung, falls dafür eine neue Aufnahme entsteht. */
    val aufnahme: String,
    val art: String,
    val standort: Standort,
    val drehung: Int,
    val seite: String? = null,
    val exemplar: String? = null,
    val wand: Long,
    val basis: Long,
    val start: Int,
)

/**
 * Das Rohbild liegt dauerhaft, bevor es verkleinert und eingetragen wird. Stirbt die App
 * dazwischen, holt der nächste Start das nach.
 */
class Rohbilder(private val dateien: Dateien, private val uhr: Uhr) {
    /** Kehrt erst zurück, wenn das Bild den Tod der App übersteht. Liefert die Kennung des Bilds. */
    fun merke(jpeg: ByteArray, drehung: Int, art: String, standort: Standort, seite: String?, exemplar: String?): String {
        val zeit = uhr.jetzt()
        val auftrag = Auftrag(
            UUID.randomUUID().toString(), UUID.randomUUID().toString(), art, standort, drehung, seite, exemplar,
            zeit.wand, zeit.basis, zeit.start,
        )
        dateien.schreibe(dateien.rohbild(auftrag.bild), jpeg)
        // Zuletzt: Erst damit gilt der Auftrag.
        dateien.schreibe(dateien.auftrag(auftrag.bild), Json.encodeToString(Auftrag.serializer(), auftrag).toByteArray())
        return auftrag.bild
    }

    /** Was noch nicht eingetragen ist, in der Reihenfolge der Aufnahme. */
    fun offene(): List<Auftrag> = dateien.auftraege()
        .mapNotNull { runCatching { Json.decodeFromString(Auftrag.serializer(), it.readText()) }.getOrNull() }
        .sortedWith(compareBy({ it.wand }, { it.bild }))

    /** Verkleinern und eintragen; das Rohbild geht erst danach. */
    suspend fun verarbeite(speicher: Speicher, auftrag: Auftrag, bereite: (ByteArray, Int) -> FertigesBild) {
        val roh = dateien.rohbild(auftrag.bild)
        if (roh.exists() && !speicher.kennt(auftrag.bild)) {
            speicher.uebernimm(auftrag, bereite(roh.readBytes(), auftrag.drehung))
        }
        // Erst der Auftrag: Ein Rohbild ohne ihn räumt der nächste Start weg.
        dateien.auftrag(auftrag.bild).delete()
        roh.delete()
    }
}
