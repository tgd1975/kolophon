package io.github.tgd1975.kolophon.erfassung.abgleich

import android.content.Context
import android.os.SystemClock
import android.provider.Settings
import io.github.tgd1975.kolophon.erfassung.BuildConfig
import io.github.tgd1975.kolophon.erfassung.daten.Zeitstempel
import kotlin.math.abs

fun interface Uhr {
    fun jetzt(): Zeitstempel

    companion object {
        fun desGeraets(context: Context) = Uhr {
            val wand = System.currentTimeMillis()
            val start = Settings.Global.getInt(context.contentResolver, Settings.Global.BOOT_COUNT, 0)
            Zeitstempel(wand, wand - SystemClock.elapsedRealtime(), start)
        }
    }
}

/** Die falsche Uhr, wie sie beim Ablehnen mit zeit_falsch gemessen wurde. */
data class Uhrfehler(val abweichung: Long, val basis: Long, val start: Int) {
    fun alsText() = "$abweichung;$basis;$start"

    companion object {
        fun lies(text: String) = text.split(';').let { Uhrfehler(it[0].toLong(), it[1].toLong(), it[2].toInt()) }
    }
}

/**
 * Regeln des Vertrags zu zeit_falsch: Geht die Uhr wieder richtig, wird von allen Zeitpunkten,
 * die mit der falschen Uhr entstanden sind, dieselbe Abweichung abgezogen.
 */
object Uhrkorrektur {
    /** Weiter in der Zukunft lehnt der Server ab. */
    const val SPIELRAUM = 5 * 60_000L

    /** Steht so an einer Aufnahme statt der Abweichung: Beim Abschluss wurde schon berichtigt. */
    const val SCHON_BERICHTIGT = 0L

    /** So nah an der Uhr des Servers gilt die Uhr wieder als richtig. */
    const val RICHTIG = BuildConfig.UHR_RICHTIG_SEKUNDEN * 1_000L

    fun istRichtig(jetzt: Zeitstempel, serverZeit: Long): Boolean = abs(jetzt.wand - serverZeit) <= RICHTIG

    /**
     * Abweichung, die ein Zeitpunkt beim Ablehnen mitbekommt, oder null. Betroffen ist, was in
     * der Zukunft liegt oder seit dem letzten Stellen der Uhr entstanden ist.
     */
    fun betroffen(zeit: Zeitstempel, jetzt: Zeitstempel, serverZeit: Long): Long? {
        val abweichung = jetzt.wand - serverZeit
        if (abweichung <= RICHTIG) return null
        val zukunft = zeit.wand > serverZeit + SPIELRAUM
        return abweichung.takeIf { zukunft || selbeUhr(zeit, jetzt.basis, jetzt.start) }
    }

    /**
     * Berichtigte Uhrzeit. Nur aufrufen, wenn die Uhr jetzt richtig geht. Im selben Start sagt
     * die Laufzeit genau, um wie viel die Uhr seither gestellt wurde; nach einem Neustart zählt
     * die beim Ablehnen gemessene Abweichung.
     */
    fun berichtige(zeit: Zeitstempel, abweichung: Long?, jetzt: Zeitstempel, fehler: Uhrfehler?): Long {
        if (zeit.start == jetzt.start) {
            val gestellt = zeit.basis - jetzt.basis
            return if (abs(gestellt) > RICHTIG) zeit.wand - gestellt else zeit.wand
        }
        if (abweichung != null && abweichung != SCHON_BERICHTIGT) return zeit.wand - abweichung
        if (fehler != null && selbeUhr(zeit, fehler.basis, fehler.start)) return zeit.wand - fehler.abweichung
        return zeit.wand
    }

    /** Falsche Uhren, die sich jetzt benennen lassen: die beim Ablehnen gemessene und alle dieses Starts. */
    fun falsche(zeiten: List<Zeitstempel>, jetzt: Zeitstempel, fehler: Uhrfehler?): List<Uhrfehler> =
        listOfNotNull(fehler) + zeiten.filter { it.start == jetzt.start && abs(it.basis - jetzt.basis) > RICHTIG }
            .map { Uhrfehler(it.basis - jetzt.basis, it.basis, it.start) }

    /** Die bekannten falschen Uhren und die neuen, jede nur einmal. */
    fun dazu(bekannte: List<Uhrfehler>, neue: List<Uhrfehler>): List<Uhrfehler> = neue.fold(bekannte) { alle, neu ->
        if (alle.any { it.start == neu.start && abs(it.basis - neu.basis) <= RICHTIG }) alle else alle + neu
    }

    /**
     * Die jetzige Uhr wurde mit dieser Abweichung gemessen und seither nicht gestellt. Dann geht sie
     * noch falsch, oder die Uhr des Servers ging nach: Wer von beiden, ist erst entschieden, wenn die
     * Uhr wieder als richtig gilt. Bis dahin wird mit dieser Abweichung nichts verschoben.
     */
    fun unentschieden(abweichung: Long, falsche: List<Uhrfehler>, jetzt: Zeitstempel): Boolean =
        falsche.any { selbeUhr(jetzt, it.basis, it.start) && abs(it.abweichung - abweichung) <= RICHTIG }

    fun liesUhren(text: String?): List<Uhrfehler> = text.orEmpty().lines().filter { it.isNotEmpty() }.map(Uhrfehler::lies)

    /**
     * Ein Zeitpunkt, der mit einer dieser Uhren entstand, um deren Abweichung berichtigt. Laufzeit
     * und Start bleiben, damit sich an der Reihenfolge nichts ändert.
     */
    fun nachtraeglich(zeit: Zeitstempel, falsche: List<Uhrfehler>): Zeitstempel =
        uhrVon(zeit, falsche)
            ?.let { Zeitstempel(zeit.wand - it.abweichung, zeit.basis - it.abweichung, zeit.start) } ?: zeit

    /** Die falsche Uhr, mit der dieser Zeitpunkt entstand, oder null. */
    fun uhrVon(zeit: Zeitstempel, falsche: List<Uhrfehler>): Uhrfehler? =
        falsche.firstOrNull { selbeUhr(zeit, it.basis, it.start) }

    private fun selbeUhr(zeit: Zeitstempel, basis: Long, start: Int) =
        zeit.start == start && abs(zeit.basis - basis) <= RICHTIG
}
