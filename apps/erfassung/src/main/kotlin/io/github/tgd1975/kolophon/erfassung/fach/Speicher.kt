package io.github.tgd1975.kolophon.erfassung.fach

import androidx.room.withTransaction
import io.github.tgd1975.kolophon.api.Eingabe
import io.github.tgd1975.kolophon.api.Standort
import io.github.tgd1975.kolophon.api.VertragJson
import io.github.tgd1975.kolophon.erfassung.abgleich.Ablage
import io.github.tgd1975.kolophon.erfassung.abgleich.Uhr
import io.github.tgd1975.kolophon.erfassung.daten.AblageZeile
import io.github.tgd1975.kolophon.erfassung.daten.AufnahmeZeile
import io.github.tgd1975.kolophon.erfassung.daten.BildZeile
import io.github.tgd1975.kolophon.erfassung.daten.Dateien
import io.github.tgd1975.kolophon.erfassung.daten.Datenbank
import io.github.tgd1975.kolophon.erfassung.daten.EreignisZeile
import io.github.tgd1975.kolophon.kamera.FertigesBild
import java.io.File
import java.util.UUID

/** Alles, was ein Mensch eingibt, kommt zuerst hier in die dauerhafte Warteschlange. */
class Speicher(
    private val db: Datenbank,
    private val dateien: Dateien,
    private val uhr: Uhr,
    private val sammlung: String,
    private val geraet: String,
) {
    private val z = db.zugriff()

    suspend fun beginne(art: String, standort: Standort, exemplar: String? = null): String {
        val id = neueKennung()
        val begonnen = uhr.jetzt()
        db.withTransaction {
            z.neu(
                AufnahmeZeile(
                    id, art, VertragJson.encodeToString(Standort.serializer(), standort), exemplar, geraet,
                    naechsteReihenfolge(), begonnen,
                ),
            )
        }
        return id
    }

    /** Mit seite ersetzt das neue Bild ein früheres derselben Seite. */
    suspend fun fuegeHinzu(aufnahme: String, bild: FertigesBild, seite: String? = null): String {
        val id = neueKennung()
        val aufgenommen = uhr.jetzt()
        // Erst die Dateien, dann die Zeile: Eine Zeile zeigt nie auf ein halbes Bild.
        dateien.schreibe(dateien.original(id), bild.jpeg)
        dateien.schreibe(dateien.vorschau(id), bild.vorschau)
        val ersetzt = db.withTransaction {
            check(z.aufnahme(aufnahme)?.abgeschlossen == null) { "Die Aufnahme ist schon abgeschlossen" }
            val vorhanden = z.bilder(aufnahme)
            // Ein Foto mit Vormerkung bleibt und geht mit, sonst ginge sie verloren.
            val (markiert, alte) = vorhanden.filter { seite != null && it.seite == seite }
                .partition { z.lies(Ablage.MARKIERT + it.id) != null }
            markiert.forEach { z.aendere(it.copy(seite = null, barcode = null)) }
            alte.forEach { z.loescheBild(it.id) }
            z.neu(
                BildZeile(
                    id, aufnahme, (vorhanden.maxOfOrNull { it.stelle } ?: 0) + 1,
                    dateien.original(id).path, dateien.vorschau(id).path, Dateien.sha256(bild.jpeg),
                    aufgenommen, seite,
                ),
            )
            alte
        }
        ersetzt.forEach(::loescheDateien)
        return id
    }

    /** Der Barcode gehört zur Rückseite, ohne sie zum ersten Bild. */
    suspend fun setzeBarcode(aufnahme: String, barcode: String) = db.withTransaction {
        val bilder = z.bilder(aufnahme)
        val ziel = bilder.firstOrNull { it.seite == "rueckseite" } ?: bilder.firstOrNull { it.seite != null }
            ?: bilder.firstOrNull() ?: return@withTransaction
        bilder.filter { it.barcode != null && it.id != ziel.id }.forEach { z.aendere(it.copy(barcode = null)) }
        z.aendere(ziel.copy(barcode = barcode))
    }

    /** false ohne Bild: Eine leere Aufnahme wird nicht abgeschlossen. */
    suspend fun schliesse(aufnahme: String): Boolean {
        val jetzt = uhr.jetzt()
        return db.withTransaction {
            val zeile = z.aufnahme(aufnahme) ?: return@withTransaction false
            if (zeile.abgeschlossen != null || z.bilder(aufnahme).isEmpty()) return@withTransaction false
            z.aendere(zeile.copy(abgeschlossen = jetzt))
            true
        }
    }

    /** Auf Wunsch des Menschen: Aufnahme samt Fotos löschen. */
    suspend fun verwerfe(aufnahme: String) {
        val bilder = db.withTransaction { z.bilder(aufnahme).also { z.loescheAufnahme(aufnahme) } }
        bilder.forEach(::loescheDateien)
    }

    suspend fun erneut(aufnahme: String) = db.withTransaction {
        z.aufnahme(aufnahme)?.let { z.aendere(it.copy(endgueltig = false, grund = null, versuche = 0)) }
        Unit
    }

    suspend fun gib(eingabe: Eingabe) {
        // Eine große Freigabe geht in Teilen, damit kein Ereignis die Grenze eines Körpers sprengt.
        val teile = if (eingabe is Eingabe.Freigegeben && eingabe.exemplare.size > FREIGABE_JE_EREIGNIS) {
            eingabe.exemplare.chunked(FREIGABE_JE_EREIGNIS).map { eingabe.copy(exemplare = it) }
        } else {
            listOf(eingabe)
        }
        val zeit = uhr.jetzt()
        db.withTransaction {
            if (eingabe is Eingabe.Vorgemerkt && eingabe.bild != null) {
                z.schreibe(AblageZeile(Ablage.MARKIERT + eingabe.bild, ""))
            }
            for (teil in teile) {
                z.neu(
                    EreignisZeile(
                        neueKennung(), naechsteReihenfolge(), geraet, sammlung, teil.art, teil.daten().toString(), zeit,
                    ),
                )
            }
        }
    }

    /** Eine endgültig abgelehnte Eingabe ausblenden. */
    suspend fun vergiss(ereignis: String) = z.loescheEreignis(ereignis)

    private suspend fun naechsteReihenfolge() = (z.letzteReihenfolge() ?: 0) + 1

    private fun neueKennung() = UUID.randomUUID().toString()

    private fun loescheDateien(bild: BildZeile) {
        bild.datei?.let { File(it).delete() }
        File(bild.vorschau).delete()
    }

    private companion object {
        const val FREIGABE_JE_EREIGNIS = 200
    }
}
