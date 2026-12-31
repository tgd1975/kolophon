package io.github.tgd1975.kolophon.erfassung.fach

import io.github.tgd1975.kolophon.erfassung.daten.Zugriff
import androidx.room.withTransaction
import io.github.tgd1975.kolophon.api.Eingabe
import io.github.tgd1975.kolophon.api.Standort
import io.github.tgd1975.kolophon.api.VertragJson
import io.github.tgd1975.kolophon.erfassung.BuildConfig
import io.github.tgd1975.kolophon.erfassung.abgleich.Ablage
import io.github.tgd1975.kolophon.erfassung.abgleich.Uhr
import io.github.tgd1975.kolophon.erfassung.abgleich.Uhrkorrektur
import io.github.tgd1975.kolophon.erfassung.daten.AblageZeile
import io.github.tgd1975.kolophon.erfassung.daten.AufnahmeZeile
import io.github.tgd1975.kolophon.erfassung.daten.BildZeile
import io.github.tgd1975.kolophon.erfassung.daten.Dateien
import io.github.tgd1975.kolophon.erfassung.daten.Datenbank
import io.github.tgd1975.kolophon.erfassung.daten.EreignisZeile
import io.github.tgd1975.kolophon.erfassung.daten.ZEITFOLGE
import io.github.tgd1975.kolophon.erfassung.daten.Zeitstempel
import io.github.tgd1975.kolophon.kamera.FertigesBild
import java.io.File
import java.util.UUID

/** Eine Aufnahme, in die noch Fotos kommen können. */
data class OffeneAufnahme(val id: String, val standort: Standort, val begonnen: Zeitstempel, val eingetragen: Boolean)

/** Alles, was ein Mensch eingibt, kommt zuerst hier in die dauerhafte Warteschlange. */
class Speicher(
    private val db: Datenbank,
    private val dateien: Dateien,
    private val uhr: Uhr,
    private val sammlung: String,
    private val geraet: String,
    private val z: Zugriff = db.zugriff(),
) {

    suspend fun beginne(art: String, standort: Standort, exemplar: String? = null): String {
        val id = neueKennung()
        val begonnen = uhr.jetzt()
        db.withTransaction { lege(id, art, standort, exemplar, begonnen) }
        return id
    }

    private suspend fun lege(
        id: String,
        art: String,
        standort: Standort,
        exemplar: String?,
        begonnen: Zeitstempel,
        abgeschlossen: Zeitstempel? = null,
    ) {
        // Ein ganzer Kasten geht über alle Böden: Boden und Platz wären falsch.
        val ort = if (art == "kasten") standort.copy(boden = null, position = null) else standort
        z.neu(
            AufnahmeZeile(
                id, art, VertragJson.encodeToString(Standort.serializer(), ort), exemplar, geraet,
                naechsteReihenfolge(), begonnen, abgeschlossen,
            ),
        )
    }

    /**
     * Nach dem Auslösen: Das Rohbild liegt dauerhaft, und sein Auftrag hält fest, zu welcher
     * Aufnahme es gehört; gewählt hat sie der Mensch mit der Seite, ohne sie beginnt eine neue.
     * Wartet dort ein Bodenwechsel, gehört er zu diesem Bild.
     */
    suspend fun merkeRohbild(
        rohbilder: Rohbilder,
        jpeg: ByteArray,
        drehung: Int,
        art: String,
        standort: Standort,
        seite: String?,
        exemplar: String?,
        aufnahme: String? = null,
    ): String {
        // Erst die Aufträge lesen: Wird einer inzwischen eingetragen, steht er in der Datenbank,
        // und ein vergebenes Zeichen ist dann auch aus dem Merker.
        val wartend = rohbilder.offene()
        // Der Standort ist der der Aufnahme, auch wenn inzwischen ein anderer gilt.
        val ort = aufnahme?.let { id ->
            wartend.firstOrNull { it.aufnahme == id }?.standort ?: z.aufnahme(id)?.let { lies(it.standort) }
        } ?: standort
        // Das Zeichen geht im selben Schreibvorgang mit wie das Bild: Nichts dazwischen verliert es.
        val wechsel = art == "kasten" && aufnahme != null && z.lies(Ablage.BODEN_WARTET + aufnahme) != null &&
            wartend.none { it.aufnahme == aufnahme && it.naechsterBoden }
        return rohbilder.merke(jpeg, drehung, art, ort, seite, exemplar, wechsel, aufnahme)
    }

    /** Die offenen Aufnahmen dieser Art, eingetragen oder erst als wartende Fotos; die zuletzt begonnene zuletzt. */
    suspend fun offene(rohbilder: Rohbilder, art: String, exemplar: String?): List<OffeneAufnahme> {
        // Erst die Aufträge, dann die Datenbank und die nur einmal: Was dazwischen eingetragen wird,
        // steht in ihr und fehlt nie in beiden.
        val wartend = rohbilder.offene().filter { it.art == art && it.exemplar == exemplar }
        val alle = z.aufnahmen()
        val eingetragen = alle.filter { it.art == art && it.exemplar == exemplar && it.abgeschlossen == null }
            .map { OffeneAufnahme(it.id, lies(it.standort), it.begonnen, eingetragen = true) }
        val bekannt = alle.mapTo(HashSet()) { it.id }
        val entstehend = wartend.filter { it.aufnahme !in bekannt }.distinctBy { it.aufnahme }
            .map { OffeneAufnahme(it.aufnahme, it.standort, it.zeit, eingetragen = false) }
        return (eingetragen + entstehend).sortedWith(compareBy(ZEITFOLGE) { it.begonnen })
    }

    /**
     * Was eine Seite ohne Rückfrage fortsetzt, also Kasten und Nachscan: das zuletzt Begonnene. Was
     * erst aus wartenden Fotos entsteht, gilt beim Kasten nur, wenn es derselbe ist.
     */
    suspend fun zuletztBegonnene(rohbilder: Rohbilder, art: String, standort: Standort?, exemplar: String?): String? =
        offene(rohbilder, art, exemplar)
            .lastOrNull { it.eingetragen || exemplar != null || it.standort.kasten == standort?.kasten }?.id

    /** Weder eingetragen noch wartend: Von der Aufnahme ist nichts mehr da. */
    suspend fun hatKeinFoto(rohbilder: Rohbilder, aufnahme: String): Boolean {
        // Wie in offene: erst die Aufträge, dann die Datenbank.
        val wartend = rohbilder.offene().any { it.aufnahme == aufnahme }
        return !wartend && z.bilder(aufnahme).isEmpty()
    }

    suspend fun istOffen(aufnahme: String): Boolean = z.aufnahme(aufnahme)?.let { it.abgeschlossen == null } == true

    suspend fun istAbgeschlossen(aufnahme: String): Boolean = z.aufnahme(aufnahme)?.abgeschlossen != null

    private fun lies(standort: String) = VertragJson.decodeFromString(Standort.serializer(), standort)

    /** Das nächste Foto dieses Kastens beginnt den Boden darunter. */
    suspend fun naechsterBoden(aufnahme: String) = z.schreibe(AblageZeile(Ablage.BODEN_WARTET + aufnahme, "1"))

    /** Solange der neue Boden noch kein Foto hat. */
    suspend fun nimmBodenwechselZurueck(aufnahme: String) = z.entferne(Ablage.BODEN_WARTET + aufnahme)

    suspend fun kennt(bild: String): Boolean = z.bild(bild) != null

    /**
     * Trägt ein Bild der Kamera samt seiner Aufnahme in einem Schritt ein: Ein Regalfoto ist
     * damit gleich abgeschlossen, bei Kasten und Buch wandert es in die offene Aufnahme.
     */
    suspend fun uebernimm(auftrag: Auftrag, bild: FertigesBild) {
        val zeit = auftrag.zeit
        schreibeDateien(auftrag.bild, bild)
        val ersetzt = db.withTransaction {
            val regalfoto = auftrag.art == "regalfoto"
            val ziel = z.aufnahme(auftrag.aufnahme)
            // Schon abgeschlossen: Dann kommt das Foto in keine andere Aufnahme, sondern in eine eigene.
            val zuSpaet = ziel?.abgeschlossen != null
            val aufnahme = if (ziel != null && !zuSpaet) {
                ziel.id
            } else {
                (if (zuSpaet) neueKennung() else auftrag.aufnahme).also {
                    lege(it, auftrag.art, auftrag.standort, auftrag.exemplar, zeit, zeit.takeIf { regalfoto || zuSpaet })
                }
            }
            if (auftrag.naechsterBoden && !zuSpaet) {
                z.entferne(Ablage.BODEN_WARTET + aufnahme)
                z.schreibe(AblageZeile(Ablage.BODEN + auftrag.bild, aufnahme))
            }
            haengeAn(aufnahme, auftrag.bild, bild, auftrag.seite, zeit).also { berichtigeNachAbschluss(aufnahme) }
        }
        ersetzt.forEach(::loescheDateien)
    }

    /** Mit seite ersetzt das neuere Bild ein älteres derselben Seite, gleich welches zuerst da war. */
    suspend fun fuegeHinzu(aufnahme: String, bild: FertigesBild, seite: String? = null): String {
        val id = neueKennung()
        val aufgenommen = uhr.jetzt()
        schreibeDateien(id, bild)
        val ersetzt = db.withTransaction {
            check(z.aufnahme(aufnahme)?.abgeschlossen == null) { "Die Aufnahme ist schon abgeschlossen" }
            haengeAn(aufnahme, id, bild, seite, aufgenommen)
        }
        ersetzt.forEach(::loescheDateien)
        return id
    }

    /** Erst die Dateien, dann die Zeile: Eine Zeile zeigt nie auf ein halbes Bild. */
    private fun schreibeDateien(id: String, bild: FertigesBild) {
        dateien.schreibe(dateien.original(id), bild.jpeg)
        dateien.schreibe(dateien.vorschau(id), bild.vorschau)
    }

    /** Nur innerhalb einer Transaktion; liefert die ersetzten oder überholten Bilder, deren Dateien weg dürfen. */
    private suspend fun haengeAn(
        aufnahme: String,
        id: String,
        bild: FertigesBild,
        seite: String?,
        aufgenommen: Zeitstempel,
    ): List<BildZeile> {
        val vorhanden = z.bilder(aufnahme)
        val neu = BildZeile(
            id, aufnahme, (vorhanden.maxOfOrNull { it.stelle } ?: 0) + 1,
            dateien.original(id).path, dateien.vorschau(id).path, Dateien.sha256(bild.jpeg),
            aufgenommen, seite,
        )
        // Ein nachgeholtes älteres Foto ist durch das neuere schon ersetzt.
        val ueberholt = seite != null &&
            vorhanden.any { it.seite == seite && ZEITFOLGE.compare(it.aufgenommen, aufgenommen) > 0 }
        if (ueberholt) return listOf(neu)
        // Ein Foto mit Vormerkung bleibt und geht mit, sonst ginge sie verloren.
        val (markiert, alte) = vorhanden.filter { seite != null && it.seite == seite }
            .partition { z.lies(Ablage.MARKIERT + it.id) != null }
        markiert.forEach { z.aendere(it.copy(seite = null, barcode = null)) }
        alte.forEach { z.loescheBild(it.id) }
        z.neu(neu)
        return alte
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
            berichtigeNachAbschluss(aufnahme)
            z.entferne(Ablage.BODEN_WARTET + aufnahme)
            true
        }
    }

    /**
     * Nur innerhalb einer Transaktion: Ist die Aufnahme abgeschlossen, bekommen ihre Zeiten aus
     * bekannt falschen Uhren die richtige Zeit. Wo noch unentschieden ist, ob die Uhr falsch ging,
     * bleiben sie, und die Abweichung steht an der Aufnahme, bis die Uhr wieder als richtig gilt.
     */
    private suspend fun berichtigeNachAbschluss(aufnahme: String) {
        val uhren = Uhrkorrektur.liesUhren(z.lies(Ablage.FALSCHE_UHREN))
        val zeile = z.aufnahme(aufnahme)?.takeIf { uhren.isNotEmpty() } ?: return
        val ende = zeile.abgeschlossen ?: return
        val jetzt = uhr.jetzt()
        val (offen, sicher) = uhren.partition { Uhrkorrektur.unentschieden(it.abweichung, uhren, jetzt) }
        val bilder = z.bilder(aufnahme)
        val zeiten = listOf(zeile.begonnen, ende) + bilder.map { it.aufgenommen }
        fun neu(zeit: Zeitstempel) = Uhrkorrektur.nachtraeglich(zeit, sicher)
        val abweichung = if (zeiten.any { neu(it) != it }) {
            Uhrkorrektur.SCHON_BERICHTIGT
        } else {
            zeiten.firstNotNullOfOrNull { Uhrkorrektur.uhrVon(it, offen) }?.abweichung
        }
        z.aendere(
            zeile.copy(
                begonnen = neu(zeile.begonnen), abgeschlossen = neu(ende),
                abweichung = zeile.abweichung ?: abweichung,
            ),
        )
        bilder.forEach { z.aendere(it.copy(aufgenommen = neu(it.aufgenommen))) }
    }

    /** Auf Wunsch des Menschen: Aufnahme samt Fotos löschen. */
    suspend fun verwerfe(aufnahme: String) {
        val bilder = db.withTransaction {
            z.bilder(aufnahme).also { bilder ->
                bilder.forEach { z.entferne(Ablage.BODEN + it.id) }
                z.entferne(Ablage.BODEN_WARTET + aufnahme)
                z.loescheAufnahme(aufnahme)
            }
        }
        bilder.forEach(::loescheDateien)
    }

    suspend fun erneut(aufnahme: String) = db.withTransaction {
        z.aufnahme(aufnahme)?.let { z.aendere(it.copy(endgueltig = false, grund = null, versuche = 0)) }
        z.entferne(Ablage.ABGELEHNTES_BILD + aufnahme)
    }

    /** Schließt eine Aufnahme ohne das Foto ab, das der Server nicht nimmt. */
    suspend fun lasseWeg(aufnahme: String) {
        val weg = db.withTransaction {
            val zeile = z.aufnahme(aufnahme) ?: return@withTransaction null
            val bilder = z.bilder(aufnahme)
            val bild = bilder.firstOrNull { it.id == z.lies(Ablage.ABGELEHNTES_BILD + aufnahme) }
            // Ohne ein einziges Foto gibt es nichts abzuschließen.
            if (bild == null || bilder.size < 2) return@withTransaction null
            z.loescheBild(bild.id)
            // Begann mit dem Bild ein Boden, beginnt er jetzt mit dem nächsten.
            if (z.lies(Ablage.BODEN + bild.id) != null) {
                z.entferne(Ablage.BODEN + bild.id)
                bilder.firstOrNull { it.stelle > bild.stelle }
                    ?.let { z.schreibe(AblageZeile(Ablage.BODEN + it.id, aufnahme)) }
            }
            z.entferne(Ablage.ABGELEHNTES_BILD + aufnahme)
            z.aendere(zeile.copy(endgueltig = false, grund = null, versuche = 0))
            bild
        }
        weg?.let(::loescheDateien)
    }

    suspend fun gib(eingabe: Eingabe) {
        // Eine große Freigabe geht in Teilen, damit kein Ereignis die Grenze eines Körpers sprengt.
        val teile = if (eingabe is Eingabe.Freigegeben && eingabe.exemplare.size > BuildConfig.FREIGABE_JE_EREIGNIS) {
            eingabe.exemplare.chunked(BuildConfig.FREIGABE_JE_EREIGNIS).map { eingabe.copy(exemplare = it) }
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
}
