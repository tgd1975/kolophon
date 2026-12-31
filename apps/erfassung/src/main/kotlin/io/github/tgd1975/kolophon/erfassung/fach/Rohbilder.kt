package io.github.tgd1975.kolophon.erfassung.fach

import io.github.tgd1975.kolophon.erfassung.daten.Zeitstempel
import io.github.tgd1975.kolophon.erfassung.daten.ZEITFOLGE
import io.github.tgd1975.kolophon.api.Standort
import io.github.tgd1975.kolophon.erfassung.BuildConfig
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
    /** Die Aufnahme, zu der das Bild gehört; gibt es sie noch nicht, entsteht sie mit dieser Kennung. */
    val aufnahme: String,
    val art: String,
    val standort: Standort,
    val drehung: Int,
    val seite: String? = null,
    val exemplar: String? = null,
    val wand: Long,
    val basis: Long,
    val start: Int,
    /** Mit diesem Bild beginnt der nächste Boden. */
    val naechsterBoden: Boolean = false,
    /** Wie oft das Eintragen schon versucht wurde. */
    val versuche: Int = 0,
) {
    val zeit get() = Zeitstempel(wand, basis, start)
}

/** Ein Bild der Kamera, das noch nicht eingetragen ist; ohne Auftrag, wenn sich der nicht lesen lässt. */
data class OffenesRohbild(val bild: String, val auftrag: Auftrag?, val lesbar: Boolean)

/**
 * Das Rohbild liegt dauerhaft, bevor es verkleinert und eingetragen wird. Stirbt die App
 * dazwischen, holt der nächste Start das nach. Was sich auch nach einigen Versuchen nicht
 * eintragen lässt, wartet auf einen Menschen; von selbst geht nie ein Foto verloren.
 */
class Rohbilder(
    private val dateien: Dateien,
    private val uhr: Uhr,
    private val hoechstens: Int = BuildConfig.ROHBILD_VERSUCHE,
    private val geaendert: () -> Unit = {},
) {
    /** Kehrt erst zurück, wenn das Bild den Tod der App übersteht. Liefert die Kennung des Bilds. */
    fun merke(
        jpeg: ByteArray,
        drehung: Int,
        art: String,
        standort: Standort,
        seite: String?,
        exemplar: String?,
        naechsterBoden: Boolean = false,
        aufnahme: String? = null,
    ): String {
        val zeit = uhr.jetzt()
        val auftrag = Auftrag(
            UUID.randomUUID().toString(), aufnahme ?: UUID.randomUUID().toString(), art, standort, drehung, seite, exemplar,
            zeit.wand, zeit.basis, zeit.start, naechsterBoden,
        )
        dateien.schreibe(dateien.rohbild(auftrag.bild), jpeg)
        // Zuletzt: Erst damit gilt der Auftrag.
        schreibe(auftrag)
        return auftrag.bild
    }

    /** Alles, was noch nicht eingetragen ist, in der Reihenfolge der Aufnahme nach Laufzeit; unlesbare Aufträge zuletzt. */
    fun liste(): List<OffenesRohbild> = dateien.auftraege()
        .mapNotNull { datei ->
            val auftrag = runCatching { Json.decodeFromString(Auftrag.serializer(), datei.readText()) }.getOrNull()
            // Gerade erst eingetragen und gelöscht: nicht unlesbar.
            if (auftrag == null && !datei.exists()) return@mapNotNull null
            OffenesRohbild(datei.nameWithoutExtension, auftrag, auftrag != null && auftrag.versuche < hoechstens)
        }
        .sortedWith(compareBy<OffenesRohbild, Zeitstempel?>(nullsLast(ZEITFOLGE)) { it.auftrag?.zeit }.thenBy { it.bild })

    fun offene(): List<Auftrag> = liste().mapNotNull { it.auftrag }

    /** Verkleinern und eintragen; das Rohbild geht erst danach. */
    suspend fun verarbeite(speicher: Speicher, auftrag: Auftrag, bereite: (ByteArray, Int) -> FertigesBild) {
        val roh = dateien.rohbild(auftrag.bild)
        if (roh.exists() && !speicher.kennt(auftrag.bild)) {
            // Vor dem Versuch zählen: Auch wenn der Prozess dabei stirbt, bleibt es bei wenigen.
            schreibe(auftrag.copy(versuche = auftrag.versuche + 1))
            val fertig = bereite(roh.readBytes(), auftrag.drehung)
            // Das Bild ist lesbar: Woran das Eintragen jetzt noch scheitert, liegt nicht an ihm.
            schreibe(auftrag.copy(versuche = 0))
            speicher.uebernimm(auftrag, fertig)
        }
        loesche(auftrag.bild)
    }

    /** Auf Wunsch des Menschen: wieder von vorn zählen. */
    fun nochEinmal(bild: String) {
        offene().firstOrNull { it.bild == bild }?.let { schreibe(it.copy(versuche = 0)) }
    }

    fun beginntBoden(auftrag: Auftrag) = schreibe(auftrag.copy(naechsterBoden = true))

    /** Auf Wunsch des Menschen oder wenn das Bild schon eingetragen ist. */
    fun verwerfe(bild: String) = loesche(bild)

    private fun schreibe(auftrag: Auftrag) {
        dateien.schreibe(dateien.auftrag(auftrag.bild), Json.encodeToString(Auftrag.serializer(), auftrag).toByteArray())
        geaendert()
    }

    private fun loesche(bild: String) {
        // Erst der Auftrag: Ein Rohbild ohne ihn räumt der nächste Start weg.
        dateien.auftrag(bild).delete()
        dateien.rohbild(bild).delete()
        geaendert()
    }
}
