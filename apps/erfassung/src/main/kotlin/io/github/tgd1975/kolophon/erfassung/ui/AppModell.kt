package io.github.tgd1975.kolophon.erfassung.ui

import android.app.Application
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateListOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.setValue
import androidx.lifecycle.AndroidViewModel
import androidx.lifecycle.viewModelScope
import io.github.tgd1975.kolophon.api.Antwort
import io.github.tgd1975.kolophon.api.ApiKlient
import io.github.tgd1975.kolophon.api.Eingabe
import io.github.tgd1975.kolophon.api.Sammlung
import io.github.tgd1975.kolophon.api.Serveradresse
import io.github.tgd1975.kolophon.api.Standort
import io.github.tgd1975.kolophon.api.VertragJson
import io.github.tgd1975.kolophon.erfassung.BuildConfig
import io.github.tgd1975.kolophon.erfassung.KolophonApp
import io.github.tgd1975.kolophon.erfassung.abgleich.AbgleichArbeit
import io.github.tgd1975.kolophon.erfassung.fach.Speicher
import io.github.tgd1975.kolophon.kamera.Ausloeser
import io.github.tgd1975.kolophon.kamera.Bildaufbereitung
import io.github.tgd1975.kolophon.kamera.Bildgrenzen
import io.github.tgd1975.kolophon.kamera.Guetegrenzen
import io.github.tgd1975.kolophon.kamera.Gueteproblem
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.ExperimentalCoroutinesApi
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.SharingStarted
import kotlinx.coroutines.flow.flatMapLatest
import kotlinx.coroutines.flow.flowOf
import kotlinx.coroutines.flow.flowOn
import kotlinx.coroutines.flow.stateIn
import kotlinx.coroutines.launch
import kotlinx.coroutines.sync.Mutex
import kotlinx.coroutines.sync.withLock
import kotlinx.coroutines.withContext

sealed interface Seite {
    /** Seiten der Leiste unten. */
    sealed interface Wurzel : Seite

    data object Aufnehmen : Wurzel
    data object Posteingang : Wurzel
    data object Verkauf : Wurzel
    data object Einrichtung : Seite
    data object Warteschlange : Seite
    data object StandortScan : Seite
    data object Regalfoto : Seite
    data object Kasten : Seite
    data class Einzelbuch(val exemplar: String?) : Seite
    data class Markieren(val bild: String) : Seite
    data class Buch(val exemplar: String) : Seite
    data class Boden(val kasten: String, val boden: String?, val aufnahme: String?) : Seite
    data class Isbn(val exemplar: String?) : Seite
}

data class Verbindung(val sammlung: Sammlung?, val adresse: Serveradresse?, val hatSchluessel: Boolean, val standort: Standort?)

/** Das zuletzt aufgenommene Bild mit den Hinweisen dazu. */
data class Zuletzt(val bild: String, val probleme: List<Gueteproblem>)

/** Außerhalb des Modells, damit eine begonnene Speicherung nie abgebrochen wird. */
private val speichern = CoroutineScope(SupervisorJob() + Dispatchers.Default)

/** Ein Bild nach dem anderen: Reihenfolge und Speicherbedarf bleiben im Rahmen. */
private val nacheinander = Mutex()

class AppModell(anwendung: Application) : AndroidViewModel(anwendung) {
    private val behaelter = (anwendung as KolophonApp).behaelter
    private val einstellungen = behaelter.einstellungen

    val seiten = mutableStateListOf<Seite>(
        if (einstellungen.sammlung == null) Seite.Einrichtung else Seite.Aufnehmen,
    )
    val seite: Seite get() = seiten.last()

    var verbindung by mutableStateOf(liesVerbindung())
        private set
    var meldung by mutableStateOf<String?>(null)

    /** Aufgenommene, noch nicht gespeicherte Bilder. */
    var inArbeit by mutableStateOf(0)
        private set
    var zuletzt by mutableStateOf<Zuletzt?>(null)
        private set
    var verbindet by mutableStateOf(false)
        private set
    var verbindungsFehler by mutableStateOf<String?>(null)
        private set

    private val sammlung = MutableStateFlow(einstellungen.sammlung?.kennung)

    @OptIn(ExperimentalCoroutinesApi::class)
    val stand = sammlung.flatMapLatest { kennung ->
        if (kennung == null) flowOf(Stand()) else beobachte(behaelter.datenbank(kennung))
    }.flowOn(Dispatchers.Default).stateIn(viewModelScope, SharingStarted.WhileSubscribed(5_000), Stand())

    val letzterLauf = behaelter.letzterLauf

    val geraet get() = einstellungen.geraet

    val dateien get() = behaelter.dateien(sammlung.value.orEmpty())

    fun klient() = behaelter.klient()

    private fun liesVerbindung() = Verbindung(
        einstellungen.sammlung, einstellungen.adresse, einstellungen.schluessel() != null, einstellungen.standort,
    )

    fun oeffne(seite: Seite) {
        if (seite is Seite.Wurzel) {
            seiten.clear()
            if (seite != Seite.Aufnehmen) seiten.add(Seite.Aufnehmen)
        }
        zuletzt = null
        seiten.add(seite)
    }

    fun zurueck() {
        if (seiten.size > 1) seiten.removeAt(seiten.lastIndex) else if (seite != Seite.Aufnehmen) oeffne(Seite.Aufnehmen)
    }

    fun standortVon(json: String): Standort = VertragJson.decodeFromString(Standort.serializer(), json)

    private fun speicher(): Speicher {
        val kennung = requireNotNull(sammlung.value) { "Nicht eingerichtet" }
        return Speicher(
            behaelter.datenbank(kennung), behaelter.dateien(kennung), behaelter.uhr, kennung, einstellungen.geraet,
        )
    }

    /** Lauf im Vordergrund; im Hintergrund übernimmt WorkManager. */
    suspend fun laufe() {
        behaelter.gleicheAb()
    }

    fun gleicheAb() {
        speichern.launch { behaelter.gleicheAb() }
        einstellungen.adresse?.let { AbgleichArbeit.plane(getApplication(), it) }
    }

    fun gib(eingabe: Eingabe) {
        speichern.launch {
            speicher().gib(eingabe)
            gleicheAb()
        }
    }

    fun setzeStandort(standort: Standort) {
        einstellungen.standort = standort
        verbindung = liesVerbindung()
    }

    fun verbinde(eingabeAdresse: String, eingabeSchluessel: String) {
        val adresse = Serveradresse.lese(eingabeAdresse)
        if (adresse == null) {
            verbindungsFehler = "Diese Adresse geht nicht. Unverschlüsselt nur http://127.0.0.1, sonst https://."
            return
        }
        val neuer = eingabeSchluessel.trim()
        if (neuer.any { it !in '!'..'~' }) {
            verbindungsFehler = "Der Schlüssel enthält Zeichen, die nicht vorkommen dürfen."
            return
        }
        val bisher = einstellungen.schluessel().takeIf { einstellungen.adresse == adresse }
        // Eine andere Adresse löscht den gespeicherten Schlüssel.
        einstellungen.setzeAdresse(adresse)
        verbindung = liesVerbindung()
        val schluessel = neuer.ifEmpty { bisher }
        if (schluessel == null) {
            verbindungsFehler = "Für diese Adresse braucht es einen Geräteschlüssel."
            return
        }
        verbindet = true
        verbindungsFehler = null
        viewModelScope.launch {
            when (val antwort = withContext(Dispatchers.IO) { ApiKlient(adresse, schluessel).info() }) {
                is Antwort.Erfolg -> {
                    einstellungen.verbinde(adresse, schluessel, antwort.wert.sammlung)
                    sammlung.value = antwort.wert.sammlung.kennung
                    verbindung = liesVerbindung()
                    gleicheAb()
                    // Bei der ersten Einrichtung gibt es noch nichts, wohin man zurück könnte.
                    if (seite == Seite.Einrichtung) oeffne(Seite.Aufnehmen)
                }
                Antwort.KeinNetz -> verbindungsFehler = ursacheText("kein_netz")
                is Antwort.Abgelehnt -> verbindungsFehler = ursacheText(
                    antwort.code ?: if (antwort.status == 401) "nicht_angemeldet" else "antwort_unlesbar",
                )
            }
            verbindet = false
        }
    }

    /** Die Version, die der Server mindestens verlangt, wenn diese App älter ist. */
    fun zuAlt(mindestens: String?): Boolean {
        fun teile(version: String) = version.split('.').map { it.toIntOrNull() ?: 0 }
        if (mindestens == null) return false
        val soll = teile(mindestens)
        val ist = teile(BuildConfig.VERSION_NAME)
        return soll.zip(ist).firstOrNull { it.first != it.second }?.let { it.first > it.second } ?: false
    }

    /**
     * Löst aus und speichert im Hintergrund, damit die Kamera gleich wieder frei ist. Bei einem
     * Kasten und einem Buch wandert das Bild in die offene Aufnahme, ein Regalfoto ist gleich fertig.
     */
    fun nimmAuf(
        ausloeser: Ausloeser,
        art: String,
        seite: String? = null,
        exemplar: String? = null,
        /** Ein Nachscan bleibt am Standort seines Buchs, ohne den aktiven zu ändern. */
        ort: Standort? = null,
        danach: () -> Unit,
    ) {
        viewModelScope.launch {
            val kamerabild = try {
                ausloeser.loeseAus()
            } catch (e: Exception) {
                meldung = "Das Foto ist nicht gelungen. Bitte noch einmal."
                danach()
                return@launch
            }
            danach()
            val speicher = speicher()
            val standort = requireNotNull(ort ?: einstellungen.standort)
            val grenzen = stand.value.info?.grenzen
            val kennung = requireNotNull(sammlung.value)
            inArbeit++
            speichern.launch {
                var neu: Zuletzt? = null
                try {
                    nacheinander.withLock {
                        val fertig = Bildaufbereitung.bereite(
                            kamerabild.jpeg,
                            kamerabild.drehung,
                            Bildgrenzen(grenzen?.bild_bytes ?: 8_000_000, grenzen?.bild_pixel ?: 16_000_000),
                        )
                        val offen = if (art == "regalfoto") {
                            null
                        } else {
                            behaelter.datenbank(kennung).zugriff().aufnahmen()
                                .lastOrNull { it.art == art && it.abgeschlossen == null && it.exemplar == exemplar }?.id
                        }
                        val aufnahme = offen ?: speicher.beginne(art, standort, exemplar)
                        val bild = speicher.fuegeHinzu(aufnahme, fertig, seite)
                        if (art == "regalfoto") speicher.schliesse(aufnahme)
                        neu = Zuletzt(
                            bild,
                            fertig.guete.probleme(
                                Guetegrenzen(BuildConfig.ZU_DUNKEL_UNTER, BuildConfig.UNSCHARF_UNTER),
                            ),
                        )
                    }
                    if (art == "regalfoto") gleicheAb()
                } catch (e: Exception) {
                    meldung = "Das Foto konnte nicht gespeichert werden."
                } finally {
                    withContext(Dispatchers.Main) {
                        neu?.let { zuletzt = it }
                        inArbeit--
                    }
                }
            }
        }
    }

    fun schliesse(aufnahme: String, barcode: String? = null, danach: () -> Unit) {
        viewModelScope.launch {
            val speicher = speicher()
            barcode?.let { speicher.setzeBarcode(aufnahme, it) }
            if (speicher.schliesse(aufnahme)) {
                gleicheAb()
                zuletzt = null
                danach()
            }
        }
    }

    fun verwerfe(aufnahme: String) {
        speichern.launch { speicher().verwerfe(aufnahme) }
        zuletzt = null
    }

    fun erneut(aufnahme: String) {
        speichern.launch {
            speicher().erneut(aufnahme)
            gleicheAb()
        }
    }

    fun vergiss(ereignis: String) {
        speichern.launch { speicher().vergiss(ereignis) }
    }

    fun allesGesehen() {
        val kennung = sammlung.value ?: return
        speichern.launch { behaelter.datenbank(kennung).zugriff().allesGesehen() }
    }
}
