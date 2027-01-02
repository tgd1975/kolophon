package io.github.tgd1975.kolophon.erfassung.ui

import io.github.tgd1975.kolophon.api.Kandidat
import io.github.tgd1975.kolophon.api.Standort
import io.github.tgd1975.kolophon.erfassung.fach.EINBAENDE
import io.github.tgd1975.kolophon.erfassung.fach.Unterschiede
import java.text.NumberFormat
import java.time.Instant
import java.time.ZoneId
import java.time.format.DateTimeFormatter
import java.util.Locale

/* Alle festen Werte des Vertrags in österreichischem Deutsch. Unbekanntes bleibt, wie es kommt. */

private val OESTERREICH = Locale.forLanguageTag("de-AT")
private val DATUM = DateTimeFormatter.ofPattern("d. MMM, HH:mm", OESTERREICH)

fun datumText(millis: Long): String = DATUM.format(Instant.ofEpochMilli(millis).atZone(ZoneId.systemDefault()))

fun ortText(kasten: String, boden: String?) = if (boden == null) "Kasten $kasten" else "Kasten $kasten · Boden $boden"

fun ortText(standort: Standort): String = buildString {
    append(ortText(standort.kasten, standort.boden))
    standort.reihe?.let { append(" · Reihe $it") }
    standort.position?.let { append(" · Platz $it") }
}

fun anzahl(n: Int, eins: String, viele: String) = "$n ${if (n == 1) eins else viele}"

fun statusText(status: String) = mapOf(
    "offen" to "Offen",
    "zurueckgehalten" to "Zurückgehalten",
    "verkaufen" to "Verkaufen",
    "antiquariat" to "Antiquariat",
    "spenden" to "Spenden",
    "entnommen" to "Entnommen",
    "abgegeben" to "Abgegeben",
    "vorhanden" to "Vorhanden",
)[status] ?: status

fun wertText(art: String) = mapOf(
    "persoenlich" to "Persönlich",
    "bibliophil" to "Bibliophil",
    "historisch" to "Historisch",
    "regional_thematisch" to "Regional oder thematisch",
    "selten" to "Selten",
    "zusammenhang" to "Zusammenhang",
    "geld" to "Geld",
    "unbestimmt" to "Ohne Angabe",
)[art] ?: art

fun entscheidungText(entscheidung: String) = mapOf(
    "behalten" to "Behalten",
    "familie" to "In der Familie weitergeben",
    "antiquariat" to "Antiquariat",
    "archiv_bibliothek" to "Archiv oder Bibliothek anbieten",
    "doch_verkaufen" to "Doch verkaufen",
)[entscheidung] ?: entscheidung

fun seiteText(seite: String) = mapOf(
    "vorderseite" to "Vorderseite",
    "ruecken" to "Rücken",
    "rueckseite" to "Rückseite",
    "impressum" to "Impressum",
)[seite] ?: seite

fun artText(art: String) = mapOf("kasten" to "Ganzer Kasten", "regalfoto" to "Regalfoto", "buch" to "Einzelnes Buch")[art] ?: art

fun feldText(feld: String) = mapOf(
    "titel" to "Titel",
    "autoren" to "Autoren",
    "uebersetzer" to "Übersetzer",
    "illustratoren" to "Illustratoren",
    "originaltitel" to "Originaltitel",
    "originalsprache" to "Originalsprache",
    "reihe" to "Reihe",
    "band" to "Band",
    "verlag" to "Verlag",
    "auflage" to "Auflage",
    "erscheinungsjahr" to "Erscheinungsjahr",
    "druckjahr" to "Druckjahr",
    "isbn" to "ISBN",
    "sprache" to "Sprache",
    "zustand" to "Zustand",
    "signiert" to "Signiert",
    "widmung" to "Widmung",
)[feld] ?: feld

fun eingabeText(art: String) = mapOf(
    "ausgabe_bestaetigt" to "Ausgabe bestätigt",
    "angabe_korrigiert" to "Angabe korrigiert",
    "isbn_gescannt" to "ISBN gescannt",
    "freigegeben" to "Freigabe",
    "vorgemerkt" to "Vorgemerkt",
    "entscheidung_besonders" to "Entscheidung",
    "status_geaendert" to "Status geändert",
    "standort_geaendert" to "Standort geändert",
    "ankauf_gemeldet" to "Ankaufsergebnis",
    "paket_zugeordnet" to "Paket",
    "doch_zwei_buecher" to "Doch zwei Bücher",
    "umstellung_geklaert" to "Welches Buch: beantwortet",
)[art] ?: art

/** Warum etwas noch nicht angekommen oder abgelehnt ist. */
fun ursacheText(ursache: String) = when (ursache) {
    "kein_netz" -> "Keine Verbindung zum Server."
    "adresse_unzulaessig" -> "Diese Adresse geht nicht. Unverschlüsselt nur http://127.0.0.1, sonst https://."
    "schluessel_zeichen" -> "Der Schlüssel enthält Zeichen, die nicht vorkommen dürfen."
    "schluessel_fehlt" -> "Für diese Adresse braucht es einen Geräteschlüssel."
    "nicht_angemeldet" -> "Der Geräteschlüssel gilt nicht."
    "geraet_falsch" -> "Dieser Schlüssel gehört zu einem anderen Gerät."
    "sammlung_falsch" -> "Der Server führt für diesen Schlüssel eine andere Sammlung."
    "zeit_falsch" -> "Die Uhr des Handys geht falsch. Bitte richtig stellen; die Eingaben bleiben erhalten."
    "intern" -> "Fehler am Server."
    "unerwartet" -> "Beim Abgleich ist etwas schiefgegangen. Es wird wieder versucht."
    "nicht_bereit" -> "Der Server ist noch nicht bereit."
    "zu_viele_anfragen" -> "Zu viele Anfragen, es geht gleich weiter."
    "antwort_unlesbar" -> "Die Antwort passt nicht. Bitte die Adresse prüfen."
    "konflikt" -> "Der Server hat schon etwas anderes gespeichert."
    "zu_gross" -> "Zu groß für den Server."
    "typ_nicht_unterstuetzt" -> "Der Server nimmt dieses Bildformat nicht."
    "ortsdaten_enthalten" -> "Der Server hat Ortsdaten im Bild gefunden."
    "pruefsumme_falsch" -> "Das Bild kam beschädigt an."
    "anfrage_ungueltig", "schema" -> "Der Server versteht die Anfrage nicht."
    "datei_fehlt" -> "Die Bilddatei fehlt."
    "nicht_gefunden" -> "Der Server kennt die Aufnahme nicht."
    "inhalt_abweichend" -> "Diese Eingabe ist schon mit anderem Inhalt angekommen."
    "zweck_falsch" -> "Passt nicht zum Zweck dieser Sammlung."
    "vorgemerkt" -> "Das Buch ist vorgemerkt und gesperrt."
    "isbn_ungueltig" -> "Die ISBN ist ungültig."
    "nicht_verfuegbar" -> "Der Server bietet das nicht an."
    else -> "Unbekannte Ursache ($ursache)."
}

/** "de" wird "Deutsch"; was niemand kennt, bleibt wie es ist. */
fun spracheText(kuerzel: String): String =
    Locale.forLanguageTag(kuerzel).getDisplayLanguage(OESTERREICH).ifEmpty { kuerzel }

fun quelleText(quelle: String) = mapOf(
    "dnb" to "Deutsche Nationalbibliothek",
    "k10plus" to "K10plus",
    "bnf" to "Bibliothèque nationale de France",
    "fantlab" to "FantLab",
    "openlibrary" to "Open Library",
    "lesung" to "aus dem Foto gelesen",
    "ki" to "KI",
    "regel" to "Regel",
    "hand" to "von Hand",
)[quelle] ?: quelle

private fun einbandText(k: Kandidat) = k.einband?.takeIf { it in EINBAENDE }

private fun seitenText(k: Kandidat) = k.seiten?.let { anzahl(it, "Seite", "Seiten") }

private fun hoeheText(k: Kandidat) =
    k.hoehe_cm?.let { "${NumberFormat.getNumberInstance(OESTERREICH).format(it)} cm" }

/** Einband, Seitenzahl und Höhe, soweit bekannt. */
fun ausstattung(k: Kandidat): List<String> = listOfNotNull(einbandText(k), seitenText(k), hoeheText(k))

/** Die Zeile einer möglichen Ausgabe: Jahr und Verlag immer, alles Weitere nur, wenn es unterscheidet. */
fun merkmale(k: Kandidat, u: Unterschiede): List<String> = listOfNotNull(
    k.erscheinungsjahr?.toString(),
    k.verlag,
    einbandText(k).takeIf { u.einband },
    seitenText(k).takeIf { u.seiten },
    hoeheText(k).takeIf { u.hoehe },
    k.auflage?.takeIf { u.auflage },
)
