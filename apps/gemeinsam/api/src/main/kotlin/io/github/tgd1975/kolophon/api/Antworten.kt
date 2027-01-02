package io.github.tgd1975.kolophon.api

import kotlinx.serialization.Serializable
import kotlinx.serialization.json.JsonObject

/*
 * Antworten dürfen innerhalb von v1 wachsen: Unbekannte Felder werden überlesen, und feste
 * Werte stehen als Text hier, damit ein neuer Wert das Lesen nicht abbricht.
 */

@Serializable
data class Info(
    val backend: String,
    val version: String,
    val api: String,
    val mindestversion_app: String,
    val faehigkeiten: List<String>,
    val sammlung: Sammlung,
    val stand: String?,
    val datenbestand: String,
    val letzte_aenderung: Long,
    val letzte_rueckmeldung: Long,
    val grenzen: Grenzen,
)

@Serializable
data class Sammlung(val kennung: String, val name: String, val zweck: String) {
    val zumAufloesen: Boolean get() = zweck == "aufloesen"
}

@Serializable
data class Grenzen(val bild_bytes: Long, val bild_pixel: Long, val bilder_je_aufnahme: Int, val json_bytes: Long)

@Serializable
data class AufnahmeStand(val aufnahme: String, val art: String, val stand: String, val bilder: List<String>)

@Serializable
data class BildStand(val bild: String, val sha256: String)

@Serializable
data class Rueckmeldungen(val eintraege: List<Rueckmeldung>, val naechste: Long, val weitere: Boolean)

@Serializable
data class Rueckmeldung(
    val nummer: Long,
    val zeitpunkt: String,
    val art: String,
    val kennung: String,
    val geloescht: Boolean,
    val daten: JsonObject?,
)

@Serializable
data class FotoMeldung(val aufnahme: String, val bild: String, val stand: String, val buecher: Int?, val meldung: String?)

@Serializable
data class BodenMeldung(
    val aufnahme: String,
    val kasten: String,
    val boden: String,
    val buecher: Int,
    val unsicher: Int,
    val unlesbar: Int,
)

@Serializable
data class Luecke(val boden: String, val hinweis: String?)

@Serializable
data class KastenMeldung(
    val aufnahme: String,
    val kasten: String,
    val boeden: Int,
    val buecher: Int,
    val unsicher: Int,
    val unlesbar: Int,
    val luecken: List<Luecke>,
)

@Serializable
data class Kandidat(
    val ausgabe: String,
    val quelle: String,
    val katalognummer: String?,
    val autoren: List<String>,
    val titel: String?,
    val verlag: String?,
    val auflage: String?,
    val erscheinungsjahr: Int?,
    val isbn: String?,
    val sprache: String?,
    val begruendung: String?,
    // Fehlen bei einem älteren Server und wo der Katalog nichts Eindeutiges sagt
    val einband: String? = null,
    val seiten: Int? = null,
    val hoehe_cm: Double? = null,
)

@Serializable
data class BuchMeldung(
    val exemplar: String,
    val aufnahme: String?,
    val standort: Standort,
    val erkennung: String,
    val bestaetigt: Boolean,
    val autor: String?,
    val titel: String?,
    val verlag: String?,
    val sprache: String?,
    val schrift: String?,
    val ausgabe: Kandidat?,
    val vorschlaege: List<Kandidat>,
    val vorgemerkt: Boolean,
    val ruecken_bild: String?,
    val mehr_ausgaben: Boolean = false,
    val umgestellt: Umstellung? = null,
)

/** Das Buch stand zuletzt anderswo und gilt als dorthin umgestellt. vergleich: passt oder unklar. */
@Serializable
data class Umstellung(
    val umstellung: String,
    val von: Standort,
    val nach: Standort,
    val vergleich: String,
    val ruecken_bild_vorher: String?,
    val ruecken_bild_nachher: String?,
)

/** Welches erfasste Buch wurde hier gesehen? Bis zur Antwort gehört die Sichtung zu keinem. */
@Serializable
data class UmstellfrageMeldung(
    val grund: String,
    val standort: Standort,
    val titel: String?,
    val autor: String?,
    val isbn: String?,
    val ruecken_bild: String?,
    val kandidaten: List<Umstellkandidat>,
)

@Serializable
data class Umstellkandidat(val exemplar: String, val standort: Standort, val ruecken_bild: String?)

@Serializable
data class VormerkungsMeldung(
    val aufnahme: String,
    val bild: String,
    val punkt: Punkt?,
    val art_des_werts: String,
    val grund: String?,
)

@Serializable
data class Aenderungen(val eintraege: List<Aenderung>, val naechste: Long, val weitere: Boolean)

@Serializable
data class Aenderung(
    val nummer: Long,
    val zeitpunkt: String,
    val art: String,
    val kennung: String,
    val geloescht: Boolean,
    val daten: JsonObject?,
)

@Serializable
data class Ausgabe(
    val ausgabe: String,
    val autoren: List<String>,
    val uebersetzer: List<String>,
    val illustratoren: List<String>,
    val titel: String?,
    val originaltitel: String?,
    val originalsprache: String?,
    val reihe: String?,
    val band: String?,
    val verlag: String?,
    val auflage: String?,
    val erscheinungsjahr: Int?,
    val druckjahr: Int?,
    val isbn: String?,
    val sprache: String?,
    val originalschreibweise: String?,
    val umschrift: String?,
    val quelle: String,
    val katalognummer: String?,
)

@Serializable
data class Gelesen(val autor: String?, val titel: String?, val verlag: String?, val sprache: String?)

@Serializable
data class Exemplar(
    val exemplar: String,
    val ausgabe: String?,
    val aufnahme: String?,
    val standort: Standort,
    val status: String,
    val erkennung: String,
    val bestaetigt: Boolean,
    val gelesen: Gelesen,
    val zustand: String?,
    val signiert: Boolean?,
    val widmung: String?,
    val isbn_gescannt: String?,
    val vorgemerkt: Boolean,
    val entscheidung: String?,
    val paket: String?,
    val angenommen: Boolean?,
    val ruecken_bild: String?,
)

@Serializable
data class EreignisErgebnis(
    val stelle: Int,
    val kennung: String?,
    val ergebnis: String,
    val grund: String?,
    val meldung: String?,
)

@Serializable
data class EreignisAntwort(val ergebnisse: List<EreignisErgebnis>)

@Serializable
data class VerkaufsVorschlag(
    val exemplar: String,
    val standort: Standort,
    val titel: String?,
    val autoren: List<String>,
    val ruecken_bild: String?,
    val weg: String?,
    val hinweis: String?,
    val begruendung: String?,
    val zurueckgehalten: Boolean,
    val isbn: String?,
    val isbn_aus_scan: Boolean,
    val status: String,
)

@Serializable
data class VerkaufsVorschlaege(val stand: String?, val eintraege: List<VerkaufsVorschlag>, val weiter: String?)

@Serializable
data class ListenEintrag(
    val isbn: String,
    val exemplar: String,
    val titel: String?,
    val standort: Standort,
    val paket: String?,
)

@Serializable
data class IsbnListe(val liste: Int, val weg: String, val eintraege: List<ListenEintrag>)

@Serializable
data class IsbnListen(val stand: String?, val listen: List<IsbnListe>)

@Serializable
data class Wertgrund(
    val art_des_werts: String,
    val grund: String?,
    val beleg: String?,
    val quelle: String,
    val sicherheit: Double?,
)

@Serializable
data class BesonderesBuch(
    val exemplar: String,
    val standort: Standort,
    val autoren: List<String>,
    val titel: String?,
    val ruecken_bild: String?,
    val gruende: List<Wertgrund>,
    val entscheidung: String?,
    val entschieden: String?,
    val notiz: String?,
)

@Serializable
data class Besondere(val stand: String?, val buecher: List<BesonderesBuch>)

@Serializable
data class Fehler(val fehler: FehlerInhalt)

@Serializable
data class FehlerInhalt(val code: String, val meldung: String, val details: FehlerDetails?)

@Serializable
data class FehlerDetails(val feld: String? = null, val fehlende: List<String>? = null, val vorgang: String? = null)
