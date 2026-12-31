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
import io.github.tgd1975.kolophon.erfassung.fach.Auftrag
import io.github.tgd1975.kolophon.erfassung.fach.OffenesRohbild
import io.github.tgd1975.kolophon.erfassung.fach.Rohbilder
import io.github.tgd1975.kolophon.erfassung.fach.Speicher
import io.github.tgd1975.kolophon.kamera.Bildaufbereitung
import io.github.tgd1975.kolophon.kamera.Bildgrenzen
import io.github.tgd1975.kolophon.kamera.FertigesBild
import io.github.tgd1975.kolophon.kamera.Guetegrenzen
import io.github.tgd1975.kolophon.kamera.Gueteproblem
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.sync.Mutex
import kotlinx.coroutines.sync.withLock
import kotlinx.coroutines.withContext
import java.io.File
import java.util.concurrent.ConcurrentHashMap

/** Die langlebigen Teile der App, einmal je Prozess. */
class Behaelter(
    private val context: Context,
    tresor: Tresor = Tresor.imGeraet(),
    private val bereiter: (ByteArray, Int, Bildgrenzen) -> FertigesBild = Bildaufbereitung::bereite,
) {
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

    fun rohbilder(sammlung: String) = Rohbilder(dateien(sammlung), uhr, geaendert = { aktualisiere(sammlung) })

    private val rohstaende = HashMap<String, MutableStateFlow<List<OffenesRohbild>>>()

    private fun rohstand(sammlung: String) =
        rohstaende.getOrPut(sammlung) { MutableStateFlow(Rohbilder(dateien(sammlung), uhr).liste()) }

    /** Was noch nicht eingetragen ist, für die Oberfläche. */
    @Synchronized
    fun offeneRohbilder(sammlung: String): StateFlow<List<OffenesRohbild>> = rohstand(sammlung)

    @Synchronized
    private fun aktualisiere(sammlung: String) {
        rohstand(sammlung).value = Rohbilder(dateien(sammlung), uhr).liste()
    }

    fun speicher(sammlung: String) =
        Speicher(datenbank(sammlung), dateien(sammlung), uhr, sammlung, einstellungen.geraet)

    private val verarbeitung = Mutex()

    /** Hinweise zur Güte je Bild, solange die App läuft. */
    val guete = ConcurrentHashMap<String, List<Gueteproblem>>()

    /**
     * Trägt die Rohbilder ein, die noch liegen, eines nach dem anderen: Reihenfolge und
     * Speicherbedarf bleiben im Rahmen. false, wenn eines nicht ging und später wieder drankommt.
     */
    suspend fun verarbeiteRohbilder(): Boolean = verarbeitung.withLock {
        val sammlung = einstellungen.sammlung?.kennung ?: return@withLock true
        val rohbilder = rohbilder(sammlung)
        val offene = withContext(Dispatchers.IO) { rohbilder.liste() }
        var alle = true
        // Im Kasten sagt die Reihenfolge, was auf welchem Boden steht: Seine folgenden Fotos warten.
        val wartendeKaesten = HashSet<String>()
        for (offen in offene) {
            val auftrag = offen.auftrag
            if (auftrag == null) {
                // Unlesbar, aber schon eingetragen: Dann ist nur der Rest liegen geblieben.
                if (datenbank(sammlung).zugriff().bild(offen.bild) != null) rohbilder.verwerfe(offen.bild)
                continue
            }
            val kasten = auftrag.art == "kasten"
            if (kasten && auftrag.aufnahme in wartendeKaesten) continue
            if (!offen.lesbar) {
                if (kasten) wartendeKaesten += auftrag.aufnahme
                continue
            }
            val gelungen = try {
                trageEin(sammlung, rohbilder, auftrag)
                true
            } catch (e: CancellationException) {
                throw e
            } catch (e: Exception) {
                false
            } catch (e: OutOfMemoryError) {
                // Zählt wie jeder Fehlschlag; das Foto bleibt liegen.
                false
            }
            if (!gelungen) {
                if (kasten) wartendeKaesten += auftrag.aufnahme
                if (rohbilder.liste().any { it.bild == offen.bild && it.lesbar }) alle = false
            }
        }
        alle
    }

    private suspend fun trageEin(sammlung: String, rohbilder: Rohbilder, auftrag: Auftrag) {
        val grenzen = requireNotNull(datenbank(sammlung).liesLang(Ablage.INFO))
            .let { VertragJson.decodeFromString(Info.serializer(), it).grenzen }
        rohbilder.verarbeite(speicher(sammlung), auftrag) { jpeg, drehung ->
            val fertig = bereiter(jpeg, drehung, Bildgrenzen(grenzen.bild_bytes, grenzen.bild_pixel))
            guete[auftrag.bild] = fertig.guete.probleme(
                Guetegrenzen(BuildConfig.ZU_DUNKEL_UNTER, BuildConfig.UNSCHARF_UNTER),
            )
            fertig
        }
    }

    /** Auf Wunsch des Menschen: Aufnahme samt Fotos, auch den noch nicht eingetragenen. */
    suspend fun verwerfe(sammlung: String, aufnahme: String) = verarbeitung.withLock {
        val zeile = datenbank(sammlung).zugriff().aufnahme(aufnahme) ?: return@withLock
        if (zeile.abgeschlossen == null) {
            val rohbilder = rohbilder(sammlung)
            rohbilder.offene().filter { it.aufnahme == aufnahme }.forEach { rohbilder.verwerfe(it.bild) }
        }
        speicher(sammlung).verwerfe(aufnahme)
    }

    /** Auf Wunsch des Menschen: ein Foto, das noch nicht eingetragen ist. */
    suspend fun verwerfeRohbild(sammlung: String, bild: String) = verarbeitung.withLock {
        val rohbilder = rohbilder(sammlung)
        val folgende = rohbilder.offene().dropWhile { it.bild != bild }
        // Begann mit dem Bild ein Boden, beginnt er mit dem nächsten wartenden; sonst wartet das Zeichen weiter.
        if (folgende.firstOrNull()?.naechsterBoden == true) {
            folgende.drop(1).firstOrNull { it.aufnahme == folgende.first().aufnahme }?.let(rohbilder::beginntBoden)
        }
        rohbilder.verwerfe(bild)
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
