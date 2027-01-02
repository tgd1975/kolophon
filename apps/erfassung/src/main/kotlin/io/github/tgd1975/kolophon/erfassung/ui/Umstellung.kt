package io.github.tgd1975.kolophon.erfassung.ui

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.width
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.unit.dp
import io.github.tgd1975.kolophon.api.Eingabe
import io.github.tgd1975.kolophon.api.Standort
import io.github.tgd1975.kolophon.api.Umstellkandidat
import io.github.tgd1975.kolophon.api.Umstellung
import io.github.tgd1975.kolophon.erfassung.fach.Umstellfrage

/** Das Ergebnis des Rückenvergleichs. Was nicht „passt“ ist, gilt als unklar. */
private fun vergleichText(u: Umstellung) = when {
    u.vergleich == "passt" -> "Die Rücken passen zusammen."
    u.ruecken_bild_vorher == null || u.ruecken_bild_nachher == null ->
        "Nicht vergleichbar: Ein Foto vom Rücken fehlt."
    else -> "Nicht sicher, ob die Rücken zusammenpassen."
}

/** Ein Rücken, oder wo er fehlt ein Satz dazu. */
@Composable
private fun Ruecken(modell: AppModell, sha256: String?, beschreibung: String) {
    if (sha256 == null) {
        Hinweis("Kein Foto")
    } else {
        ServerBild(modell, sha256, beschreibung, Modifier.width(48.dp).height(144.dp))
    }
}

@Composable
private fun Platz(
    modell: AppModell,
    wann: String,
    standort: Standort,
    sha256: String?,
    beschreibung: String,
    modifier: Modifier,
) {
    Column(modifier, verticalArrangement = Arrangement.spacedBy(4.dp)) {
        Text(wann, style = MaterialTheme.typography.labelLarge)
        Ruecken(modell, sha256, beschreibung)
        Hinweis(ortText(standort))
    }
}

/** Alter und neuer Platz samt Rücken, und der Weg zurück, wenn es doch zwei Bücher sind. */
@Composable
fun UmstellungInhalt(modell: AppModell, u: Umstellung) {
    var fragt by rememberSaveable { mutableStateOf(false) }
    Text(vergleichText(u))
    Row(horizontalArrangement = Arrangement.spacedBy(12.dp)) {
        Platz(modell, "Vorher", u.von, u.ruecken_bild_vorher, "Rücken vorher", Modifier.weight(1f))
        Platz(modell, "Jetzt", u.nach, u.ruecken_bild_nachher, "Rücken jetzt", Modifier.weight(1f))
    }
    OutlinedButton({ fragt = true }) { Text("Doch zwei Bücher") }
    if (fragt) {
        Frage(
            "Doch zwei Bücher?",
            "Ja, zwei",
            { fragt = false },
            {
                fragt = false
                modell.gib(Eingabe.DochZweiBuecher(u.umstellung))
            },
        ) {
            Text("Eines steht dann wieder am alten Platz, das andere am neuen.")
            Text("Zusammenlegen lässt sich das nicht mehr.")
        }
    }
}

private fun grundText(grund: String) = when (grund) {
    "mehrere_passen" -> "Mehrere Bücher kommen in Frage."
    "wohnung_unbekannt" -> "Vielleicht steht es in einer anderen Wohnung."
    else -> null
}

@Composable
private fun Kandidat(modell: AppModell, k: Umstellkandidat, beiWahl: () -> Unit) {
    Row(horizontalArrangement = Arrangement.spacedBy(12.dp)) {
        Ruecken(modell, k.ruecken_bild, "Rücken eines möglichen Buchs")
        Column(verticalArrangement = Arrangement.spacedBy(4.dp)) {
            Text("Bisher: ${ortText(k.standort)}")
            OutlinedButton(beiWahl) { Text("Das ist es") }
        }
    }
}

/** Eine offene Sichtung: Welches erfasste Buch ist es, oder keines davon? */
@Composable
fun UmstellfrageKarte(modell: AppModell, frage: Umstellfrage) {
    var keines by rememberSaveable { mutableStateOf(false) }
    val m = frage.meldung
    fun antworte(gemeint: String?) = modell.gib(Eingabe.UmstellungGeklaert(frage.kennung, gemeint))
    Karte {
        Text("Welches Buch ist das?", style = MaterialTheme.typography.titleMedium)
        Row(horizontalArrangement = Arrangement.spacedBy(12.dp)) {
            Ruecken(modell, m.ruecken_bild, "Rücken gerade gesehen")
            Column(verticalArrangement = Arrangement.spacedBy(4.dp)) {
                Text(m.titel ?: "Titel unlesbar")
                m.autor?.let { Text(it) }
                m.isbn?.let { Text("ISBN $it") }
                Hinweis("Gesehen: ${ortText(m.standort)}")
            }
        }
        grundText(m.grund)?.let { Hinweis(it) }
        for (k in m.kandidaten) Kandidat(modell, k) { antworte(k.exemplar) }
        OutlinedButton({ keines = true }) { Text("Keines davon") }
    }
    if (keines) {
        Frage(
            "Keines davon?",
            "Ja, ein eigenes Buch",
            { keines = false },
            {
                keines = false
                antworte(null)
            },
        ) { Text("Zusammenlegen lässt sich das später nicht mehr.") }
    }
}
