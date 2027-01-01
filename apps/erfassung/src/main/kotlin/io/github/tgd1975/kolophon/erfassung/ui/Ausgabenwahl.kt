package io.github.tgd1975.kolophon.erfassung.ui

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.material3.Button
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.ui.Modifier
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.unit.dp
import io.github.tgd1975.kolophon.api.Eingabe
import io.github.tgd1975.kolophon.api.Kandidat
import io.github.tgd1975.kolophon.erfassung.fach.Buch
import io.github.tgd1975.kolophon.erfassung.fach.Unterschiede
import io.github.tgd1975.kolophon.erfassung.fach.unterschiede

/** Die möglichen Ausgaben eines Buchs, je mit „Bestätigen“. */
@Composable
fun Ausgabenwahl(modell: AppModell, buch: Buch) {
    val kandidaten = (listOfNotNull(buch.ausgabe) + buch.vorschlaege).distinctBy { it.ausgabe }
    val u = unterschiede(kandidaten)
    val mehrere = kandidaten.size > 1
    Ueberschrift("Ausgaben zur Wahl")
    if (buch.mehrAusgaben) Hinweis("Der Katalog hat noch mehr Treffer. Deine Ausgabe ist vielleicht nicht dabei.")
    // Kommen alle aus derselben Quelle, steht sie nur einmal da.
    if (mehrere && !u.quelle) Hinweis("Quelle: ${quelleText(kandidaten.first().quelle)}")
    for (k in kandidaten) {
        Karte {
            if (mehrere) ImVergleich(k, u) else Allein(k)
            k.begruendung?.let { Hinweis(it) }
            Button({ modell.gib(Eingabe.AusgabeBestaetigt(buch.exemplar, k.ausgabe)) }) { Text("Bestätigen") }
        }
    }
}

/** Ohne Vergleich steht da, was der Katalog nennt. */
@Composable
private fun Allein(k: Kandidat) {
    Text(k.titel ?: "Ohne Titel", style = MaterialTheme.typography.titleMedium)
    if (k.autoren.isNotEmpty()) Text(k.autoren.joinToString(", "))
    val angaben = listOfNotNull(k.verlag, k.auflage, k.erscheinungsjahr?.toString()) + ausstattung(k) +
        listOfNotNull(k.isbn, k.sprache?.let(::spracheText), quelleText(k.quelle))
    Hinweis(angaben.joinToString(" · "))
}

/** Jahr, Verlag und ISBN, dazu nur, worin sich die Ausgaben unterscheiden. */
@Composable
private fun ImVergleich(k: Kandidat, u: Unterschiede) {
    // Die Vorlesefunktion liest die Angaben einer Ausgabe in einem Zug.
    Column(Modifier.semantics(mergeDescendants = true) {}, verticalArrangement = Arrangement.spacedBy(4.dp)) {
        val zeile = merkmale(k, u)
        if (u.titel || zeile.isEmpty() && k.isbn == null) {
            Text(k.titel ?: "Ohne Titel", style = MaterialTheme.typography.titleMedium)
        }
        if (u.autoren && k.autoren.isNotEmpty()) Text(k.autoren.joinToString(", "))
        if (zeile.isNotEmpty()) {
            Text(
                zeile.joinToString(" · "),
                style = MaterialTheme.typography.titleMedium,
                modifier = Modifier.semantics { contentDescription = zeile.joinToString(", ") },
            )
        }
        k.isbn?.let { Text("ISBN $it") }
        val sonst = listOfNotNull(
            k.sprache?.takeIf { u.sprache }?.let(::spracheText), quelleText(k.quelle).takeIf { u.quelle },
        )
        if (sonst.isNotEmpty()) Hinweis(sonst.joinToString(" · "))
    }
}
