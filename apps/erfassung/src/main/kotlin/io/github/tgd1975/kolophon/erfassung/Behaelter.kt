package io.github.tgd1975.kolophon.erfassung

import android.content.Context
import io.github.tgd1975.kolophon.api.ApiKlient
import io.github.tgd1975.kolophon.api.Info
import io.github.tgd1975.kolophon.api.VertragJson
import io.github.tgd1975.kolophon.api.Werte
import io.github.tgd1975.kolophon.erfassung.abgleich.Abgleich
import io.github.tgd1975.kolophon.erfassung.abgleich.Ablage
import io.github.tgd1975.kolophon.erfassung.abgleich.Lauf
import io.github.tgd1975.kolophon.erfassung.abgleich.Uhr
import io.github.tgd1975.kolophon.erfassung.daten.Dateien
import io.github.tgd1975.kolophon.erfassung.daten.Datenbank
import io.github.tgd1975.kolophon.erfassung.daten.Einstellungen
import io.github.tgd1975.kolophon.erfassung.daten.Tresor
import io.github.tgd1975.kolophon.erfassung.daten.liesLang
import io.github.tgd1975.kolophon.erfassung.fach.Rohbilder
import io.github.tgd1975.kolophon.erfassung.fach.Speicher
import io.github.tgd1975.kolophon.kamera.Bildaufbereitung
import io.github.tgd1975.kolophon.kamera.Bildgrenzen
import io.github.tgd1975.kolophon.kamera.Guetegrenzen
import io.github.tgd1975.kolophon.kamera.Gueteproblem
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.sync.Mutex
import kotlinx.coroutines.sync.withLock
import kotlinx.coroutines.withContext
import java.io.File
import java.util.concurrent.ConcurrentHashMap

/** Die langlebigen Teile der App, einmal je Prozess. */
class Behaelter(private val context: Context, tresor: Tresor = Tresor.imGeraet()) {
    val einstellungen =
        Einstellungen(context.getSharedPreferences("einstellungen", Context.MODE_PRIVATE), tresor)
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

    fun rohbilder(sammlung: String) = Rohbilder(dateien(sammlung), uhr)

    fun speicher(sammlung: String) =
        Speicher(datenbank(sammlung), dateien(sammlung), uhr, sammlung, einstellungen.geraet)

    private val verarbeitung = Mutex()

    /** Hinweise zur Güte je Bild, solange die App läuft. */
    val guete = ConcurrentHashMap<String, List<Gueteproblem>>()

    /**
     * Trägt die Rohbilder ein, die noch liegen, eines nach dem anderen: Reihenfolge und
     * Speicherbedarf bleiben im Rahmen. false, wenn eines nicht ging; es bleibt liegen.
     */
    suspend fun verarbeiteRohbilder(): Boolean = verarbeitung.withLock {
        val sammlung = einstellungen.sammlung?.kennung ?: return@withLock true
        val rohbilder = rohbilder(sammlung)
        val offene = withContext(Dispatchers.IO) { rohbilder.offene() }
        if (offene.isEmpty()) return@withLock true
        var alle = true
        for (auftrag in offene) {
            try {
                val grenzen = requireNotNull(datenbank(sammlung).liesLang(Ablage.INFO))
                    .let { VertragJson.decodeFromString(Info.serializer(), it).grenzen }
                rohbilder.verarbeite(speicher(sammlung), auftrag) { jpeg, drehung ->
                    val fertig = Bildaufbereitung.bereite(
                        jpeg, drehung, Bildgrenzen(grenzen.bild_bytes, grenzen.bild_pixel),
                    )
                    guete[auftrag.bild] = fertig.guete.probleme(
                        Guetegrenzen(BuildConfig.ZU_DUNKEL_UNTER, BuildConfig.UNSCHARF_UNTER),
                    )
                    fertig
                }
            } catch (e: CancellationException) {
                throw e
            } catch (e: Exception) {
                alle = false
            }
        }
        alle
    }

    /** Beim Start: wegräumen, was ein Abbruch liegen ließ. */
    suspend fun raeumeAuf() = verarbeitung.withLock {
        val sammlung = einstellungen.sammlung?.kennung ?: return@withLock
        withContext(Dispatchers.IO) {
            val bekannt = datenbank(sammlung).zugriff().alleBilder().flatMap { listOfNotNull(it.datei, it.vorschau) }
            // Eine Stunde Abstand: Was gerade entsteht, hat noch keine Zeile.
            dateien(sammlung).raeume(bekannt.toSet(), System.currentTimeMillis() - 3_600_000)
        }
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
