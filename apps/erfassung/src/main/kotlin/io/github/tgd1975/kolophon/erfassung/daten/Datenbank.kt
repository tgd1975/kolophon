package io.github.tgd1975.kolophon.erfassung.daten

import android.content.Context
import androidx.room.Dao
import androidx.room.Database
import androidx.room.Embedded
import androidx.room.Entity
import androidx.room.ForeignKey
import androidx.room.Index
import androidx.room.Insert
import androidx.room.OnConflictStrategy
import androidx.room.PrimaryKey
import androidx.room.Query
import androidx.room.Room
import androidx.room.RoomDatabase
import androidx.room.Update
import io.github.tgd1975.kolophon.api.Werte
import kotlinx.coroutines.flow.Flow

/** Zeitpunkt einer Eingabe mit allem, was eine verstellte Uhr später berichtigen lässt. */
data class Zeitstempel(
    /** Uhr des Handys in Millisekunden. */
    val wand: Long,
    /** wand minus Laufzeit seit dem Start: ändert sich, wenn jemand die Uhr stellt. */
    val basis: Long,
    /** Zählt die Starts des Geräts. */
    val start: Int,
)

/** Was früher war, nach Start und Laufzeit: Eine verstellte Uhr dreht nichts um. */
val ZEITFOLGE: Comparator<Zeitstempel> = compareBy({ it.start }, { it.wand - it.basis })

@Entity(tableName = "aufnahme")
data class AufnahmeZeile(
    @PrimaryKey val id: String,
    val art: String,
    /** Standort als JSON. */
    val standort: String,
    val exemplar: String?,
    val geraet: String,
    val reihenfolge: Long,
    @Embedded(prefix = "begonnen_") val begonnen: Zeitstempel,
    @Embedded(prefix = "abgeschlossen_") val abgeschlossen: Zeitstempel? = null,
    /** Der Server kennt die Aufnahme. */
    val angelegt: Boolean = false,
    /** Der Server hat den Abschluss bestätigt. */
    val fertig: Boolean = false,
    /** Ursache, warum sie noch nicht angekommen ist. */
    val grund: String? = null,
    /** Erneutes Senden ändert nichts; die Fotos bleiben, bis ein Mensch entscheidet. */
    val endgueltig: Boolean = false,
    val versuche: Int = 0,
    /** Abweichung der Uhr, mit der diese Zeitpunkte entstanden sind. */
    val abweichung: Long? = null,
)

@Entity(
    tableName = "bild",
    foreignKeys = [ForeignKey(AufnahmeZeile::class, ["id"], ["aufnahme"], onDelete = ForeignKey.CASCADE)],
    indices = [Index("aufnahme")],
)
data class BildZeile(
    @PrimaryKey val id: String,
    val aufnahme: String,
    val stelle: Int,
    /** Pfad des Originals; null, sobald der Server die Aufnahme bestätigt hat. */
    val datei: String?,
    /** Verkleinertes Bild zum Ansehen und Antippen. */
    val vorschau: String,
    val sha256: String,
    @Embedded(prefix = "aufgenommen_") val aufgenommen: Zeitstempel,
    val seite: String? = null,
    val barcode: String? = null,
    val hochgeladen: Boolean = false,
)

object Zustand {
    const val WARTET = "wartet"
    const val GESENDET = "gesendet"
    const val ABGELEHNT = "abgelehnt"
}

@Entity(tableName = "ereignis")
data class EreignisZeile(
    @PrimaryKey val kennung: String,
    val reihenfolge: Long,
    val geraet: String,
    val sammlung: String,
    val art: String,
    /** daten des Ereignisses als JSON. */
    val daten: String,
    @Embedded(prefix = "zeit_") val zeit: Zeitstempel,
    val zustand: String = Zustand.WARTET,
    val grund: String? = null,
    val meldung: String? = null,
    /** Uhr des Servers bei der Annahme. */
    val angenommenAm: Long? = null,
    val abweichung: Long? = null,
)

/** Steht statt der Daten eines Eintrags, der zu groß war, um ihn zu speichern. */
const val ABGEWIESEN = "null"

object Quelle {
    const val RUECKMELDUNG = "rueckmeldung"
    const val AENDERUNG = "aenderung"
}

/** Letzter Stand eines Eintrags aus results oder changes. */
@Entity(tableName = "eintrag", primaryKeys = ["quelle", "art", "kennung"])
data class EintragZeile(
    val quelle: String,
    val art: String,
    val kennung: String,
    val nummer: Long,
    val zeitpunkt: String,
    val daten: String,
    val neu: Boolean,
)

/** Einzelne Werte und zwischengespeicherte Antworten, je Name eine Zeile. */
@Entity(tableName = "ablage")
data class AblageZeile(@PrimaryKey val name: String, val inhalt: String)

@Dao
interface Zugriff {
    @Query("SELECT * FROM aufnahme ORDER BY reihenfolge")
    fun beobachteAufnahmen(): Flow<List<AufnahmeZeile>>

    @Query("SELECT * FROM aufnahme ORDER BY reihenfolge")
    suspend fun aufnahmen(): List<AufnahmeZeile>

    @Query("SELECT * FROM aufnahme WHERE id = :id")
    suspend fun aufnahme(id: String): AufnahmeZeile?

    @Insert suspend fun neu(aufnahme: AufnahmeZeile)

    @Update suspend fun aendere(aufnahme: AufnahmeZeile)

    @Query("DELETE FROM aufnahme WHERE id = :id")
    suspend fun loescheAufnahme(id: String)

    @Query("SELECT * FROM bild ORDER BY aufnahme, stelle")
    fun beobachteBilder(): Flow<List<BildZeile>>

    @Query("SELECT * FROM bild WHERE aufnahme = :aufnahme ORDER BY stelle")
    suspend fun bilder(aufnahme: String): List<BildZeile>

    @Query("SELECT * FROM bild WHERE id = :id")
    suspend fun bild(id: String): BildZeile?

    @Query("SELECT * FROM bild")
    suspend fun alleBilder(): List<BildZeile>

    @Insert suspend fun neu(bild: BildZeile)

    @Update suspend fun aendere(bild: BildZeile)

    @Query("DELETE FROM bild WHERE id = :id")
    suspend fun loescheBild(id: String)

    @Query("SELECT * FROM ereignis ORDER BY reihenfolge")
    fun beobachteEreignisse(): Flow<List<EreignisZeile>>

    @Query("SELECT * FROM ereignis ORDER BY reihenfolge")
    suspend fun ereignisse(): List<EreignisZeile>

    @Insert suspend fun neu(ereignis: EreignisZeile)

    @Update suspend fun aendere(ereignis: EreignisZeile)

    @Query("DELETE FROM ereignis WHERE kennung = :kennung")
    suspend fun loescheEreignis(kennung: String)

    @Query(
        "SELECT MAX(r) FROM (SELECT MAX(reihenfolge) AS r FROM aufnahme " +
            "UNION ALL SELECT MAX(reihenfolge) AS r FROM ereignis)",
    )
    suspend fun letzteReihenfolge(): Long?

    @Query("SELECT * FROM eintrag")
    fun beobachteEintraege(): Flow<List<EintragZeile>>

    @Query("SELECT * FROM eintrag")
    suspend fun eintraege(): List<EintragZeile>

    @Insert(onConflict = OnConflictStrategy.REPLACE)
    suspend fun setze(eintrag: EintragZeile)

    @Query("DELETE FROM eintrag WHERE quelle = :quelle AND art = :art AND kennung = :kennung")
    suspend fun loescheEintrag(quelle: String, art: String, kennung: String)

    @Query("DELETE FROM eintrag WHERE quelle = :quelle")
    suspend fun loescheEintraege(quelle: String)

    @Query("UPDATE eintrag SET neu = 0 WHERE neu = 1")
    suspend fun allesGesehen()

    @Query("SELECT * FROM ablage")
    fun beobachteAblage(): Flow<List<AblageZeile>>

    @Query("SELECT inhalt FROM ablage WHERE name = :name")
    suspend fun lies(name: String): String?

    @Insert(onConflict = OnConflictStrategy.REPLACE)
    suspend fun schreibe(zeile: AblageZeile)

    @Query("DELETE FROM ablage WHERE name = :name")
    suspend fun entferne(name: String)

    @Query("DELETE FROM ablage WHERE name = :name OR name LIKE :name || '#%'")
    suspend fun entferneMitTeilen(name: String)
}

@Database(
    entities = [AufnahmeZeile::class, BildZeile::class, EreignisZeile::class, EintragZeile::class, AblageZeile::class],
    version = 1,
)
abstract class Datenbank : RoomDatabase() {
    abstract fun zugriff(): Zugriff

    companion object {
        /** Jede Sammlung hat ihre eigene Datei: keine Abfrage über mehrere Sammlungen. */
        fun dateiname(sammlung: String): String {
            require(Werte.SAMMLUNG.matches(sammlung)) { "Keine Sammlungskennung" }
            return "sammlung-$sammlung.db"
        }

        fun oeffne(context: Context, sammlung: String): Datenbank =
            Room.databaseBuilder(context, Datenbank::class.java, dateiname(sammlung)).build()
    }
}
