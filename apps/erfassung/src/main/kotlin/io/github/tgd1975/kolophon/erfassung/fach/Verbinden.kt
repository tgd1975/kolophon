package io.github.tgd1975.kolophon.erfassung.fach

import io.github.tgd1975.kolophon.api.Antwort
import io.github.tgd1975.kolophon.api.ApiKlient
import io.github.tgd1975.kolophon.api.Info
import io.github.tgd1975.kolophon.api.Serveradresse
import io.github.tgd1975.kolophon.api.Werte
import io.github.tgd1975.kolophon.erfassung.daten.Einstellungen
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext

sealed interface Verbunden {
    data class Ja(val info: Info) : Verbunden

    /** ursache wie beim Abgleich, für den Text am Bildschirm. */
    data class Nein(val ursache: String) : Verbunden
}

/**
 * Die Einrichtung: Adresse und Schlüssel prüfen, beim Server fragen, erst dann speichern. Ein
 * gespeicherter Schlüssel geht nur an die Adresse, für die er gespeichert wurde.
 */
suspend fun verbinde(
    einstellungen: Einstellungen,
    eingabeAdresse: String,
    eingabeSchluessel: String,
    /** Legt die Auskunft ab: Die Grenzen für Fotos gelten schon vor dem ersten Abgleich. */
    merke: suspend (Info) -> Unit = {},
    frage: suspend (Serveradresse, String) -> Antwort<Info> = { adresse, schluessel ->
        withContext(Dispatchers.IO) { ApiKlient(adresse, schluessel).info() }
    },
): Verbunden {
    val adresse = Serveradresse.lese(eingabeAdresse) ?: return Verbunden.Nein("adresse_unzulaessig")
    val neuer = eingabeSchluessel.trim()
    if (neuer.any { it !in '!'..'~' }) return Verbunden.Nein("schluessel_zeichen")
    val bisher = einstellungen.schluessel().takeIf { einstellungen.adresse == adresse }
    // Eine andere Adresse löscht den gespeicherten Schlüssel.
    einstellungen.setzeAdresse(adresse)
    val schluessel = neuer.ifEmpty { bisher } ?: return Verbunden.Nein("schluessel_fehlt")
    return when (val antwort = frage(adresse, schluessel)) {
        // Die Kennung wird Teil von Dateinamen: nur übernehmen, was der Vertrag zulässt.
        is Antwort.Erfolg -> if (Werte.SAMMLUNG.matches(antwort.wert.sammlung.kennung)) {
            // Zuerst die Auskunft: Wer verbunden ist, hat sie.
            merke(antwort.wert)
            einstellungen.verbinde(adresse, schluessel, antwort.wert.sammlung)
            Verbunden.Ja(antwort.wert)
        } else {
            Verbunden.Nein("antwort_unlesbar")
        }
        Antwort.KeinNetz -> Verbunden.Nein("kein_netz")
        is Antwort.Abgelehnt -> Verbunden.Nein(
            antwort.code ?: if (antwort.status == 401) "nicht_angemeldet" else "antwort_unlesbar",
        )
    }
}
