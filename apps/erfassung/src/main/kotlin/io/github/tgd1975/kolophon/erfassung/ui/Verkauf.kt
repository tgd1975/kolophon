package io.github.tgd1975.kolophon.erfassung.ui

import android.content.ClipData
import android.content.ClipboardManager
import android.content.Context
import android.content.Intent
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.material3.Button
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.unit.dp
import io.github.tgd1975.kolophon.api.IsbnListe
import io.github.tgd1975.kolophon.api.Werte

private val REITER = listOf("Besondere", "ISBN-Listen", "Pakete", "Vorschläge")

private fun alsText(liste: IsbnListe) = liste.eintraege.joinToString("\n") { it.isbn }

private fun kopiere(context: Context, text: String) {
    context.getSystemService(ClipboardManager::class.java).setPrimaryClip(ClipData.newPlainText("ISBN", text))
}

private fun teile(context: Context, text: String) {
    val senden = Intent(Intent.ACTION_SEND).setType("text/plain").putExtra(Intent.EXTRA_TEXT, text)
    context.startActivity(Intent.createChooser(senden, "ISBN-Liste teilen"))
}

@Composable
fun Verkauf(modell: AppModell, stand: Stand) {
    var reiter by rememberSaveable { mutableStateOf(REITER.first()) }
    var entscheiden by remember { mutableStateOf<String?>(null) }
    val context = LocalContext.current
    LazyColumn(
        Modifier.fillMaxSize(),
        contentPadding = PaddingValues(16.dp),
        verticalArrangement = Arrangement.spacedBy(8.dp),
    ) {
        item {
            Column {
                Marken(REITER, reiter, { it }) { reiter = it }
                Hinweis(stand.erreicht?.let { "Stand vom ${datumText(it)}" } ?: "Noch nie abgeglichen")
            }
        }
        when (reiter) {
            "Besondere" -> {
                if (stand.besondere.isEmpty()) item { Text("Keine besonderen Bücher.") }
                items(stand.besondere, key = { it.exemplar }) { b ->
                    Karte(beiKlick = { modell.oeffne(Seite.Buch(b.exemplar)) }) {
                        Text(b.titel ?: "Titel unlesbar", style = MaterialTheme.typography.titleMedium)
                        if (b.autoren.isNotEmpty()) Text(b.autoren.joinToString(", "))
                        Hinweis(ortText(b.standort))
                        for (g in b.gruende) {
                            Text("${wertText(g.art_des_werts)}: ${g.grund ?: "ohne Angabe"}")
                            g.beleg?.let { Hinweis("Beleg: $it") }
                        }
                        val entscheidung = b.entscheidung
                        if (entscheidung == null) {
                            Button({ entscheiden = b.exemplar }) { Text("Entscheiden") }
                        } else {
                            Text("Entschieden: ${entscheidungText(entscheidung)}")
                            b.notiz?.let { Hinweis(it) }
                            TextButton({ entscheiden = b.exemplar }) { Text("Ändern") }
                        }
                    }
                }
            }
            "ISBN-Listen" -> {
                if (stand.listen.isEmpty()) item { Text("Noch keine ISBN-Listen. Sie entstehen aus gescannten ISBNs.") }
                for (liste in stand.listen) {
                    item(key = "liste-${liste.liste}-${liste.weg}") {
                        Column {
                            Ueberschrift("Liste ${liste.liste} · ${statusText(liste.weg)} · ${liste.eintraege.size} ISBN")
                            Reihe {
                                TextButton({ kopiere(context, alsText(liste)) }) { Text("Kopieren") }
                                TextButton({ teile(context, alsText(liste)) }) { Text("Teilen") }
                            }
                        }
                    }
                    items(liste.eintraege, key = { "${liste.liste}-${liste.weg}-${it.exemplar}" }) { e ->
                        Karte(beiKlick = { modell.oeffne(Seite.Buch(e.exemplar)) }) {
                            Text(e.titel ?: "Titel unlesbar", style = MaterialTheme.typography.titleMedium)
                            Text(e.isbn)
                            Hinweis(ortText(e.standort) + (e.paket?.let { " · Paket $it" } ?: ""))
                            Ankauf(modell, e.exemplar, stand.buecher[e.exemplar]?.angenommen)
                        }
                    }
                }
            }
            "Pakete" -> {
                if (stand.pakete.isEmpty()) item { Text("Noch keine Pakete. Die Zuordnung steht beim Buch.") }
                for ((paket, buecher, gesperrt) in stand.pakete) {
                    item(key = "paket-$paket") {
                        Column {
                            Ueberschrift("Paket $paket · ${anzahl(buecher.size, "Buch", "Bücher")}")
                            if (gesperrt.isNotEmpty()) {
                                Warnung(
                                    anzahl(
                                        gesperrt.size, "Buch ist gesperrt und zählt", "Bücher sind gesperrt und zählen",
                                    ) + " nicht zum Paket. Bitte herausnehmen.",
                                )
                                for (buch in gesperrt) {
                                    TextButton({ modell.oeffne(Seite.Buch(buch.exemplar)) }) {
                                        Text("${buch.titel ?: "Titel unlesbar"} · ${ortText(buch.standort)}")
                                    }
                                }
                            }
                        }
                    }
                    items(buecher, key = { "p-${it.exemplar}" }) { BuchKarte(modell, it) }
                }
            }
            else -> {
                if (stand.vorschlaege.isEmpty()) item { Text("Noch keine Vorschläge.") }
                if (stand.vorschlaegeGekuerzt) {
                    item { Warnung("Es sind mehr. Am Handy sind nur die ersten ${stand.vorschlaege.size}.") }
                }
                items(stand.vorschlaege, key = { it.exemplar }) { v ->
                    Karte(beiKlick = { modell.oeffne(Seite.Buch(v.exemplar)) }) {
                        Text(v.titel ?: "Titel unlesbar", style = MaterialTheme.typography.titleMedium)
                        if (v.autoren.isNotEmpty()) Text(v.autoren.joinToString(", "))
                        Hinweis(ortText(v.standort))
                        val weg = v.weg
                        when {
                            v.zurueckgehalten -> Warnung("Zurückgehalten")
                            weg != null -> Text("Weg: ${statusText(weg)}")
                            else -> Text("Kein Weg")
                        }
                        v.hinweis?.let { Text(it) }
                        if (v.hinweis in Werte.HINDERNISSE) {
                            stand.offeneFreigabe(v.exemplar)?.let { FreigabeUnterwegs(it) }
                        }
                        v.begruendung?.let { Hinweis(it) }
                    }
                }
            }
        }
    }
    entscheiden?.let { Entscheiden(modell, stand, it) { entscheiden = null } }
}
