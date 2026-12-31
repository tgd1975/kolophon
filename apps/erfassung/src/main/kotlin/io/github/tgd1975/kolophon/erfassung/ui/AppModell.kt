package io.github.tgd1975.kolophon.erfassung.ui

import kotlinx.coroutines.withTimeoutOrNull
import java.util.UUID
import io.github.tgd1975.kolophon.erfassung.fach.OffeneAufnahme
import androidx.compose.runtime.mutableStateMapOf
import android.app.Application
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateListOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.setValue
import androidx.lifecycle.AndroidViewModel
import androidx.lifecycle.viewModelScope
import io.github.tgd1975.kolophon.erfassung.daten.schreibeLang
import io.github.tgd1975.kolophon.erfassung.abgleich.Ablage
import io.github.tgd1975.kolophon.api.Info
import io.github.tgd1975.kolophon.api.Eingabe
import io.github.tgd1975.kolophon.api.Sammlung
import io.github.tgd1975.kolophon.api.Serveradresse
import io.github.tgd1975.kolophon.api.Standort
import io.github.tgd1975.kolophon.api.VertragJson
import io.github.tgd1975.kolophon.erfassung.daten.AufnahmeZeile
import io.github.tgd1975.kolophon.erfassung.BuildConfig
import io.github.tgd1975.kolophon.erfassung.KolophonApp
import io.github.tgd1975.kolophon.erfassung.abgleich.AbgleichArbeit
import io.github.tgd1975.kolophon.erfassung.fach.Speicher
import io.github.tgd1975.kolophon.erfassung.fach.Verbunden
import io.github.tgd1975.kolophon.erfassung.fach.verbinde
import io.github.tgd1975.kolophon.kamera.Kamerabild
import io.github.tgd1975.kolophon.kamera.Gueteproblem
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.ExperimentalCoroutinesApi
import kotlinx.coroutines.Job
import kotlinx.coroutines.NonCancellable
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.SharingStarted
import kotlinx.coroutines.flow.combine
import kotlinx.coroutines.flow.flatMapLatest
import kotlinx.coroutines.flow.flowOf
import kotlinx.coroutines.flow.flowOn
import kotlinx.coroutines.flow.stateIn
import kotlinx.coroutines.launch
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
    /** aufnahme: aus der Warteschlange gewählt, dann wird nicht gefragt. */
    data class Einzelbuch(val exemplar: String?, val aufnahme: String? = null) : Seite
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
    private var ausloesungen by mutableIntStateOf(0)

    /** Die Kamera löst gerade aus. */
    val loestAus: Boolean get() = ausloesungen > 0

    /** Was zuletzt gedrückt wurde und gespeichert sein muss, bevor das nächste Foto kommt. */
    private var davor: Job? = null

    /** Ein Foto, das nicht gelang, weil die Seite schon verlassen war; gilt bis zum nächsten Seitenwechsel. */
    var verpasst by mutableStateOf<String?>(null)
        private set

    /** Je offener Seite die Aufnahme, in die sie fotografiert. Gewählt wird beim Öffnen, nicht beim Eintragen. */
    private val ziele = mutableStateMapOf<Seite, String>()

    fun ziel(hier: Seite): String? = ziele[hier]

    fun waehle(hier: Seite, aufnahme: String) {
        if (hier in seiten) ziele[hier] = aufnahme
    }

    fun neueAufnahme(hier: Seite) = waehle(hier, UUID.randomUUID().toString())

    fun vergissZiel(hier: Seite) {
        ziele.remove(hier)
    }

    /** Keine Seite fotografiert mehr in diese Aufnahme. */
    private fun vergissAufnahme(aufnahme: String) {
        ziele.filterValues { it == aufnahme }.keys.toList().forEach(ziele::remove)
    }

    /**
     * Beim Öffnen einer Kamera-Seite. Liefert das offene Buch, nach dem der Mensch gefragt werden
     * muss; sonst ist die Aufnahme damit gewählt.
     */
    suspend fun oeffneAufnahme(hier: Seite): OffeneAufnahme? {
        davor?.join()
        val kennung = sammlung.value ?: return null
        val rohbilder = behaelter.rohbilder(kennung)
        val standort = einstellungen.standort
        if (hier is Seite.Einzelbuch && hier.exemplar == null && hier.aufnahme == null) {
            val offen = withContext(Dispatchers.IO) { speicher().offene(rohbilder, "buch", null) }.lastOrNull()
            if (offen != null) return offen
        }
        val bisher = withContext(Dispatchers.IO) {
            when {
                hier is Seite.Kasten -> speicher().zuletztBegonnene(rohbilder, "kasten", standort, null)
                hier !is Seite.Einzelbuch -> null
                // Ist das gewählte Buch inzwischen abgeschlossen, beginnt ein neues.
                hier.aufnahme != null -> hier.aufnahme.takeIf { speicher().istOffen(it) }
                hier.exemplar != null -> speicher().zuletztBegonnene(rohbilder, "buch", standort, hier.exemplar)
                else -> null
            }
        }
        if (bisher == null) neueAufnahme(hier) else waehle(hier, bisher)
        return null
    }

    private fun nacheinander(bereich: CoroutineScope = speichern, tun: suspend () -> Unit) {
        val vorher = davor
        davor = bereich.launch {
            vorher?.join()
            tun()
        }
    }

    var zuletzt by mutableStateOf<Zuletzt?>(null)
        private set
    var verbindet by mutableStateOf(false)
        private set
    var verbindungsFehler by mutableStateOf<String?>(null)
        private set

    private val sammlung = MutableStateFlow(einstellungen.sammlung?.kennung)

    @OptIn(ExperimentalCoroutinesApi::class)
    val stand = sammlung.flatMapLatest { kennung ->
        if (kennung == null) {
            flowOf(Stand())
        } else {
            combine(beobachte(behaelter.datenbank(kennung)), behaelter.offeneRohbilder(kennung)) { stand, roh ->
                stand.copy(rohbilder = roh)
            }
        }
    }.flowOn(Dispatchers.Default).stateIn(viewModelScope, SharingStarted.WhileSubscribed(5_000), Stand())

    val letzterLauf = behaelter.letzterLauf

    val geraet get() = einstellungen.geraet

    val dateien get() = behaelter.dateien(sammlung.value.orEmpty())

    private fun liesVerbindung() = Verbindung(
        einstellungen.sammlung, einstellungen.adresse, einstellungen.schluessel() != null, einstellungen.standort,
    )

    fun oeffne(seite: Seite) {
        if (seite is Seite.Wurzel) {
            seiten.clear()
            if (seite != Seite.Aufnehmen) seiten.add(Seite.Aufnehmen)
        }
        zuletzt = null
        verpasst = null
        // Neu geöffnet, wird neu gewählt.
        ziele.remove(seite)
        seiten.add(seite)
    }

    fun zurueck() {
        verpasst = null
        if (seiten.size > 1) seiten.removeAt(seiten.lastIndex) else if (seite != Seite.Aufnehmen) oeffne(Seite.Aufnehmen)
        ziele.keys.retainAll(seiten.toSet())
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

    private suspend fun merkeAuskunft(info: Info) {
        behaelter.datenbank(info.sammlung.kennung)
            .schreibeLang(Ablage.INFO, VertragJson.encodeToString(Info.serializer(), info))
    }

    fun verbinde(eingabeAdresse: String, eingabeSchluessel: String) {
        verbindet = true
        verbindungsFehler = null
        viewModelScope.launch {
            val ergebnis = verbinde(einstellungen, eingabeAdresse, eingabeSchluessel, merke = ::merkeAuskunft)
            // Auch ohne Erfolg: Eine andere Adresse hat den Schlüssel gelöscht.
            verbindung = liesVerbindung()
            when (ergebnis) {
                is Verbunden.Ja -> {
                    sammlung.value = ergebnis.info.sammlung.kennung
                    verbindung = liesVerbindung()
                    holeNach()
                    gleicheAb()
                    // Bei der ersten Einrichtung gibt es noch nichts, wohin man zurück könnte.
                    if (seite == Seite.Einrichtung) oeffne(Seite.Aufnehmen)
                }
                is Verbunden.Nein -> verbindungsFehler = ursacheText(ergebnis.ursache)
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
     * Löst aus, legt das Rohbild ab und trägt es im Hintergrund ein. danach(true) heißt: Das Bild
     * übersteht ab jetzt auch den Tod der App; erst dann zählt es.
     */
    fun nimmAuf(
        loeseAus: suspend () -> Kamerabild,
        art: String,
        seite: String? = null,
        exemplar: String? = null,
        /** Ein Nachscan bleibt am Standort seines Buchs, ohne den aktiven zu ändern. */
        ort: Standort? = null,
        danach: (gelungen: Boolean) -> Unit,
    ) {
        ausloesungen++
        // Was beim Drücken galt: die Seite, der Standort und das, was noch zu speichern ist.
        val hier = seiten.last()
        val aktiv = ort ?: einstellungen.standort
        val aufnahme = ziele[hier]
        // Nach dem Abschließen oder Verwerfen steht der Knopf noch einen Augenblick da.
        val seiteZu = art == "kasten" && hier != Seite.Kasten || art == "buch" && hier !is Seite.Einzelbuch
        val vorher = davor
        viewModelScope.launch {
            val bild = try {
                vorher?.join()
                // Sonst entstünde eine eigene Aufnahme mit diesem einen Foto. Noch ist nichts ausgelöst.
                check(!seiteZu && (aufnahme == null || !speicher().istAbgeschlossen(aufnahme))) {
                    "Die Aufnahme ist schon zu"
                }
                // Meldet sich die Kamera nicht, ist nach dem Zeitlimit Schluss; ein späteres Bild verfällt.
                val kamerabild = withTimeoutOrNull(BuildConfig.AUSLOESEN_SEKUNDEN * 1_000L) { loeseAus() }
                    ?: error("Die Kamera antwortet nicht")
                val standort = requireNotNull(aktiv)
                val rohbilder = behaelter.rohbilder(requireNotNull(sammlung.value))
                withContext(Dispatchers.IO + NonCancellable) {
                    speicher().merkeRohbild(
                        rohbilder, kamerabild.jpeg, kamerabild.drehung, art, standort, seite, exemplar, aufnahme,
                    )
                }
            } catch (e: CancellationException) {
                throw e
            } catch (e: Exception) {
                val text = "Das Foto ist nicht gelungen. Bitte noch einmal."
                // Wer die Seite inzwischen verlassen hat, erfährt es dort, wo er jetzt ist.
                if (seiten.last() == hier && !seiteZu) meldung = text else verpasst = text
                danach(false)
                return@launch
            } finally {
                ausloesungen--
            }
            danach(true)
            trageEin(bild, art == "regalfoto")
        }
    }

    private fun trageEin(bild: String?, senden: Boolean) {
        inArbeit++
        speichern.launch {
            var gelungen = false
            try {
                gelungen = behaelter.verarbeiteRohbilder()
                if (senden) gleicheAb()
            } finally {
                withContext(Dispatchers.Main) {
                    if (!gelungen) {
                        meldung = "Ein Foto liegt am Handy, ließ sich aber noch nicht eintragen. " +
                            "Die App holt das nach."
                    } else if (bild != null) {
                        zuletzt = Zuletzt(bild, behaelter.guete[bild].orEmpty())
                    }
                    inArbeit--
                }
            }
        }
    }

    /** Was beim letzten Mal nicht mehr eingetragen wurde. */
    private fun holeNach() {
        val kennung = sammlung.value ?: return
        viewModelScope.launch {
            val offen = withContext(Dispatchers.IO) { behaelter.rohbilder(kennung).offene() }
            if (offen.isNotEmpty()) trageEin(null, senden = true)
        }
    }

    init {
        holeNach()
        speichern.launch { behaelter.raeumeAuf() }
    }

    fun schliesse(aufnahme: String, barcode: String? = null, danach: () -> Unit) {
        // Während die Kamera auslöst, steht nicht fest, ob das Foto noch dazugehört.
        if (loestAus) return
        nacheinander(viewModelScope) {
            val speicher = speicher()
            // Ein Foto, das noch nicht eingetragen ist, gehört noch dazu.
            if (fehltEinFoto(aufnahme)) return@nacheinander
            barcode?.let { speicher.setzeBarcode(aufnahme, it) }
            if (speicher.schliesse(aufnahme)) {
                gleicheAb()
                zuletzt = null
                danach()
            }
        }
    }

    private suspend fun fehltEinFoto(aufnahme: String): Boolean {
        val kennung = sammlung.value ?: return false
        return withContext(Dispatchers.IO) { behaelter.rohbilder(kennung).offene() }.any { it.aufnahme == aufnahme }
    }

    fun naechsterBoden(aufnahme: String) {
        nacheinander { speicher().naechsterBoden(aufnahme) }
    }

    fun nimmBodenwechselZurueck(aufnahme: String) {
        nacheinander { speicher().nimmBodenwechselZurueck(aufnahme) }
    }

    /** Noch einmal versuchen, was am Handy liegt. */
    fun trageNach() = trageEin(null, senden = true)

    fun nochEinmal(bild: String) {
        val kennung = sammlung.value ?: return
        viewModelScope.launch {
            withContext(Dispatchers.IO) { behaelter.rohbilder(kennung).nochEinmal(bild) }
            trageNach()
        }
    }

    fun verwerfeRohbild(bild: String) {
        val kennung = sammlung.value ?: return
        nacheinander {
            val rohbilder = behaelter.rohbilder(kennung)
            val aufnahme = rohbilder.offene().firstOrNull { it.bild == bild }?.aufnahme
            behaelter.verwerfeRohbild(kennung, bild)
            // Ohne ein einziges Foto fotografiert keine Seite mehr in diese Aufnahme; ihr Barcode geht mit.
            if (aufnahme != null && speicher().hatKeinFoto(rohbilder, aufnahme)) {
                withContext(Dispatchers.Main) { vergissAufnahme(aufnahme) }
            }
            // Was dahinter gewartet hat, ist jetzt dran.
            speichern.launch { if (behaelter.verarbeiteRohbilder()) gleicheAb() }
        }
    }

    fun merkeBarcode(aufnahme: String, barcode: String) {
        speichern.launch { speicher().setzeBarcode(aufnahme, barcode) }
    }

    /** Ein Foto, das der Server nicht lesen konnte, noch einmal aufnehmen: dorthin, wo es war. */
    fun holeFotoNach(aufnahme: AufnahmeZeile) {
        val exemplar = aufnahme.exemplar
        // Ein Nachscan bleibt am Standort seines Buchs, ohne den aktiven zu ändern.
        if (exemplar == null) setzeStandort(standortVon(aufnahme.standort))
        oeffne(
            when (aufnahme.art) {
                "buch" -> Seite.Einzelbuch(exemplar)
                "kasten" -> Seite.Kasten
                else -> Seite.Regalfoto
            },
        )
    }

    /** false, solange die Kamera auslöst: Das Foto gehörte vielleicht dazu. */
    fun verwerfe(aufnahme: String): Boolean {
        if (loestAus) return false
        val kennung = sammlung.value ?: return false
        nacheinander { behaelter.verwerfe(kennung, aufnahme) }
        vergissAufnahme(aufnahme)
        zuletzt = null
        return true
    }

    fun erneut(aufnahme: String) {
        speichern.launch {
            speicher().erneut(aufnahme)
            gleicheAb()
        }
    }

    fun lasseWeg(aufnahme: String) {
        speichern.launch {
            speicher().lasseWeg(aufnahme)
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
