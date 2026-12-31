package io.github.tgd1975.kolophon.erfassung

import android.content.Context
import io.github.tgd1975.kolophon.api.ApiKlient
import io.github.tgd1975.kolophon.api.Werte
import io.github.tgd1975.kolophon.erfassung.abgleich.Abgleich
import io.github.tgd1975.kolophon.erfassung.abgleich.Lauf
import io.github.tgd1975.kolophon.erfassung.abgleich.Uhr
import io.github.tgd1975.kolophon.erfassung.daten.Dateien
import io.github.tgd1975.kolophon.erfassung.daten.Datenbank
import io.github.tgd1975.kolophon.erfassung.daten.Einstellungen
import io.github.tgd1975.kolophon.erfassung.daten.Tresor
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.sync.Mutex
import kotlinx.coroutines.sync.withLock
import java.io.File

/** Die langlebigen Teile der App, einmal je Prozess. */
class Behaelter(private val context: Context) {
    val einstellungen =
        Einstellungen(context.getSharedPreferences("einstellungen", Context.MODE_PRIVATE), Tresor.imGeraet())
    val uhr = Uhr.desGeraets(context)
    private val datenbanken = HashMap<String, Datenbank>()
    private val sperre = Mutex()

    /** Ergebnis des letzten Laufs; null, solange keiner war. */
    val letzterLauf = MutableStateFlow<Lauf?>(null)

    @Synchronized
    fun datenbank(sammlung: String): Datenbank =
        datenbanken.getOrPut(sammlung) { Datenbank.oeffne(context, sammlung) }

    fun dateien(sammlung: String): Dateien {
        require(Werte.SAMMLUNG.matches(sammlung)) { "Keine Sammlungskennung" }
        return Dateien(File(context.filesDir, sammlung))
    }

    fun klient(): ApiKlient? = einstellungen.zugang()?.let { (adresse, schluessel) -> ApiKlient(adresse, schluessel) }

    /** null, solange die App nicht eingerichtet ist. Nie zwei Läufe zugleich. */
    suspend fun gleicheAb(): Lauf? = sperre.withLock {
        val sammlung = einstellungen.sammlung?.kennung ?: return@withLock null
        val klient = klient() ?: return@withLock null
        Abgleich(datenbank(sammlung), dateien(sammlung), klient, uhr, sammlung).laufe()
            .also { letzterLauf.value = it }
    }
}
