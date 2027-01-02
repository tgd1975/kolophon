package io.github.tgd1975.kolophon.erfassung.ui

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.material3.Button
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.unit.dp
import io.github.tgd1975.kolophon.api.Eingabe
import io.github.tgd1975.kolophon.api.KastenMeldung
import io.github.tgd1975.kolophon.api.Standort
import io.github.tgd1975.kolophon.api.VerkaufsVorschlag
import io.github.tgd1975.kolophon.erfassung.fach.Buch
import io.github.tgd1975.kolophon.erfassung.fach.Sicht
import io.github.tgd1975.kolophon.erfassung.fach.ausgabeZurFreigabe
import io.github.tgd1975.kolophon.erfassung.fach.nachStandort

/** Eine Zeile für ein Buch, in allen Listen gleich. */
@Composable
fun BuchKarte(modell: AppModell, buch: Buch) {
    Karte(beiKlick = { modell.oeffne(Seite.Buch(buch.exemplar)) }) {
        Row(horizontalArrangement = Arrangement.spacedBy(12.dp)) {
            buch.rueckenBild?.let { ServerBild(modell, it, "Buchrücken", Modifier.width(32.dp).height(96.dp)) }
            Column {
                Text(buch.titel ?: "Titel unlesbar", style = MaterialTheme.typography.titleMedium)
                buch.autor?.let { Text(it) }
                Hinweis(ortText(buch.standort))
                buch.umgestellt?.let { Hinweis("Umgestellt von ${ortText(it.von)}") }
                val marken = listOfNotNull(
                    "unsicher".takeIf { !buch.bestaetigt && buch.erkennung == "unsicher" },
                    "unlesbar".takeIf { !buch.bestaetigt && buch.erkennung == "unlesbar" },
                    // Sonst trägt ein sicher erkanntes Buch keine Marke, und nichts sagte, warum es hier steht
                    "Ausgabe offen".takeIf { buch.ausgabeOffen && buch.erkennung == "sicher" },
                    "vorgemerkt".takeIf { buch.vorgemerkt },
                    "wartet auf Versand".takeIf { buch.ausstehend },
                )
                if (marken.isNotEmpty()) Warnung(marken.joinToString(" · "))
            }
        }
    }
}

private fun luecken(kasten: KastenMeldung) = kasten.luecken.joinToString { l ->
    "Lücke auf Boden ${l.boden}" + (l.hinweis?.let { " ($it)" } ?: "")
}

private fun kastenText(k: KastenMeldung) =
    "Kasten ${k.kasten}: ${anzahl(k.boeden, "Boden", "Böden")}, ${anzahl(k.buecher, "Buch", "Bücher")}, " +
        "${k.unsicher} unsicher, ${k.unlesbar} unlesbar"

@Composable
fun Posteingang(modell: AppModell, stand: Stand) {
    val p = stand.posteingang
    val hindernisse = stand.hindernisse()
    var alle by rememberSaveable { mutableStateOf(false) }
    var titelFuer by rememberSaveable { mutableStateOf<String?>(null) }
    var entscheidungFuer by rememberSaveable { mutableStateOf<String?>(null) }
    LazyColumn(
        Modifier.fillMaxSize(),
        contentPadding = PaddingValues(16.dp),
        verticalArrangement = Arrangement.spacedBy(8.dp),
    ) {
        item {
            Hinweis(stand.erreicht?.let { "Stand vom ${datumText(it)}" } ?: "Noch nie abgeglichen")
        }
        if (stand.unlesbar > 0) {
            item {
                Warnung(
                    anzahl(stand.unlesbar, "Eintrag vom Server lässt", "Einträge vom Server lassen") +
                        " sich nicht lesen. Vielleicht ist die App zu alt.",
                )
            }
        }
        if (p.leer && hindernisse.isEmpty()) item { Text("Noch keine Rückmeldungen.") }
        if (p.fehlgeschlagen.isNotEmpty() || p.luecken.isNotEmpty()) item { Ueberschrift("Nachfotografieren") }
        items(p.fehlgeschlagen) { foto ->
            val bild = stand.bilder.firstOrNull { it.id == foto.bild }
            // Fehlt, wenn ein anderes Gerät fotografiert hat.
            val aufnahme = stand.aufnahmen.firstOrNull { it.id == foto.aufnahme }
            Karte {
                Text("Ein Foto konnte nicht verarbeitet werden.")
                aufnahme?.let { Text(ortText(modell.standortVon(it.standort))) }
                foto.meldung?.let { Hinweis(it) }
                aufnahme?.let { TextButton({ modell.holeFotoNach(it) }) { Text("Nachholen") } }
                if (bild != null) {
                    DateiBild(bild.vorschau, "Das Foto", Modifier.height(120.dp))
                    TextButton({ modell.oeffne(Seite.Markieren(bild.id)) }) { Text("Im Foto vormerken") }
                }
            }
        }
        items(p.luecken) { kasten ->
            Karte(beiKlick = { modell.oeffne(Seite.Boden(kasten.kasten, null, kasten.aufnahme)) }) {
                Text(kastenText(kasten))
                Warnung(luecken(kasten))
                Reihe {
                    for (boden in kasten.luecken.map { it.boden }.distinct()) {
                        TextButton(
                            {
                                modell.setzeStandort(Standort(kasten.kasten, boden))
                                modell.oeffne(Seite.Regalfoto)
                            },
                        ) { Text("Boden $boden nachholen") }
                    }
                }
            }
        }
        val offeneFragen = p.vormerkungen.isNotEmpty() || p.unsicher.isNotEmpty() || hindernisse.isNotEmpty() ||
            p.fragen.isNotEmpty()
        if (offeneFragen || stand.vorschlaegeGekuerzt) item { Ueberschrift("Offene Fragen") }
        items(p.fragen, key = { "umstellfrage-${it.kennung}" }) { UmstellfrageKarte(modell, it, stand.buecher) }
        items(p.vormerkungen) { v ->
            val bild = stand.bilder.firstOrNull { it.id == v.bild }
            Karte {
                Text("Vorgemerkt, aber noch kein Buch gefunden: ${wertText(v.art_des_werts)}")
                v.grund?.let { Hinweis(it) }
                bild?.let { DateiBild(it.vorschau, "Das Foto", Modifier.height(120.dp)) }
            }
        }
        items(hindernisse, key = { "hindernis-${it.exemplar}" }) { v ->
            HindernisKarte(modell, stand, v, { entscheidungFuer = v.exemplar }) { titelFuer = v.exemplar }
        }
        if (stand.vorschlaegeGekuerzt) {
            item {
                Hinweis(
                    "Am Handy sind nur die ersten Verkaufsvorschläge. " +
                        "Weitere Bücher mit offenen Fragen können hier fehlen.",
                )
            }
        }
        items(p.unsicher, key = { it.exemplar }) { BuchKarte(modell, it) }
        if (p.umgestellt.isNotEmpty()) item { Ueberschrift("Umgestellt") }
        // Eigener Schlüssel: Dasselbe Buch kann auch unter den unsicheren stehen.
        items(p.umgestellt, key = { "umgestellt-${it.exemplar}" }) { buch ->
            Karte(beiKlick = { modell.oeffne(Seite.Buch(buch.exemplar)) }) {
                Text(buch.titel ?: "Titel unlesbar", style = MaterialTheme.typography.titleMedium)
                buch.autor?.let { Text(it) }
                UmstellungInhalt(modell, buch)
            }
        }
        if (p.boeden.isNotEmpty() || p.kaesten.isNotEmpty()) item { Ueberschrift("Gelesen") }
        items(p.kaesten) { kasten ->
            Karte(beiKlick = { modell.oeffne(Seite.Boden(kasten.kasten, null, kasten.aufnahme)) }) {
                Text(kastenText(kasten))
            }
        }
        items(p.boeden) { boden ->
            Karte(beiKlick = { modell.oeffne(Seite.Boden(boden.kasten, boden.boden, boden.aufnahme)) }) {
                Text(
                    "${ortText(boden.kasten, boden.boden)}: ${anzahl(boden.buecher, "Buch", "Bücher")}, " +
                        "${boden.unsicher} unsicher, ${boden.unlesbar} unlesbar",
                )
            }
        }
        if (p.wartend.isNotEmpty()) {
            item { Ueberschrift("In Arbeit") }
            item { Hinweis(anzahl(p.wartend.size, "Foto wird noch gelesen.", "Fotos werden noch gelesen.")) }
        }
        if (p.erkannt.isNotEmpty()) {
            item {
                TextButton({ alle = !alle }) {
                    Text("Erkannt (${p.erkannt.size}) ${if (alle) "ausblenden" else "zeigen"}")
                }
            }
            if (alle) items(p.erkannt, key = { it.exemplar }) { BuchKarte(modell, it) }
        }
    }
    titelFuer?.let { exemplar ->
        stand.zumKorrigieren(exemplar)?.let { Korrigieren(modell, it, { titelFuer = null }, "titel") }
    }
    entscheidungFuer?.let { Entscheiden(modell, stand, it) { entscheidungFuer = null } }
}

@Composable
private fun HindernisKarte(
    modell: AppModell,
    stand: Stand,
    vorschlag: VerkaufsVorschlag,
    beiEntscheiden: () -> Unit,
    beiTitel: () -> Unit,
) {
    val buch = stand.buecher[vorschlag.exemplar]
    Karte(beiKlick = { modell.oeffne(Seite.Buch(vorschlag.exemplar)) }) {
        Row(horizontalArrangement = Arrangement.spacedBy(12.dp)) {
            vorschlag.ruecken_bild?.let {
                ServerBild(modell, it, "Buchrücken", Modifier.width(32.dp).height(96.dp))
            }
            Column {
                Text(buch?.titel ?: vorschlag.titel ?: "Titel unlesbar", style = MaterialTheme.typography.titleMedium)
                (buch?.autor ?: vorschlag.autoren.joinToString(", ").ifEmpty { null })?.let { Text(it) }
                Hinweis(ortText(buch?.standort ?: vorschlag.standort))
            }
        }
        HindernisInhalt(stand, vorschlag, beiEntscheiden, beiTitel)
    }
}

@Composable
fun BodenSeite(modell: AppModell, stand: Stand, seite: Seite.Boden) {
    val buecher = stand.buecher.values
        .filter { it.standort.kasten == seite.kasten && (seite.boden == null || it.standort.boden == seite.boden) }
        .filter { it.status != "abgegeben" }
        .sortedWith(nachStandort)
    val freigegeben = Sicht.freigegeben(stand.ereignisse, seite.kasten, seite.boden)
    val fotos = seite.aufnahme?.let(stand::bilderVon).orEmpty()
    LazyColumn(
        Modifier.fillMaxSize(),
        contentPadding = PaddingValues(16.dp),
        verticalArrangement = Arrangement.spacedBy(8.dp),
    ) {
        item { Ueberschrift(ortText(seite.kasten, seite.boden)) }
        item {
            GrosserKnopf(
                if (freigegeben) "Freigegeben" else "Freigeben (${anzahl(buecher.size, "Buch", "Bücher")})",
                aktiv = !freigegeben && buecher.isNotEmpty(),
            ) {
                modell.gib(
                    Eingabe.Freigegeben(
                        seite.kasten, seite.boden,
                        buecher.map { Eingabe.Gesehen(it.exemplar, ausgabeZurFreigabe(it)) },
                    ),
                )
            }
        }
        item { Hinweis("Die Freigabe bestätigt sicher erkannte Bücher. Unsichere gelten nur als gesehen und bleiben offen.") }
        items(buecher, key = { it.exemplar }) { BuchKarte(modell, it) }
        if (fotos.isNotEmpty()) {
            item { Ueberschrift("Fotos") }
            items(fotos, key = { it.id }) { bild ->
                Karte(beiKlick = { modell.oeffne(Seite.Markieren(bild.id)) }) {
                    DateiBild(bild.vorschau, "Foto ${bild.stelle}", Modifier.height(160.dp))
                    Text("Im Foto vormerken")
                }
            }
        }
    }
}

private enum class BuchDialog { KORRIGIEREN, TITEL, VORMERKEN, STATUS, STANDORT, PAKET, ENTSCHEIDEN }

@Composable
fun BuchSeite(modell: AppModell, stand: Stand, exemplar: String) {
    var dialog by rememberSaveable { mutableStateOf<BuchDialog?>(null) }
    val buch = stand.buecher[exemplar]
    val besonders = stand.besondere.firstOrNull { it.exemplar == exemplar }
    val zumAufloesen = modell.verbindung.sammlung?.zumAufloesen == true
    val hindernis = stand.hindernis(exemplar)
    val nachfoto = @Composable {
        if (zumAufloesen && exemplar in stand.nachfotoUnterwegs) {
            Hinweis("Nachfoto noch nicht verarbeitet: Bis dahin steht das Buch in keiner Liste und keinem Paket.")
        }
    }
    Blatt {
        if (buch == null) {
            // Aus einer Verkaufsliste kann ein Buch kommen, zu dem noch keine Rückmeldung da ist.
            Text(besonders?.titel ?: hindernis?.titel ?: "Zu diesem Buch liegt am Handy noch nichts vor.")
            nachfoto()
            if (hindernis != null) {
                Hinweis(ortText(hindernis.standort))
                Karte {
                    HindernisInhalt(stand, hindernis, { dialog = BuchDialog.ENTSCHEIDEN }) { dialog = BuchDialog.TITEL }
                }
            } else if (besonders != null) {
                GrosserKnopf("Entscheiden") { dialog = BuchDialog.ENTSCHEIDEN }
            }
        } else {
            buch.rueckenBild?.let { ServerBild(modell, it, "Buchrücken", Modifier.height(200.dp)) }
            Text(buch.titel ?: "Titel unlesbar", style = MaterialTheme.typography.headlineSmall)
            buch.autor?.let { Text(it) }
            val zeilen = listOfNotNull(
                buch.verlag, buch.vorgaben["auflage"], buch.vorgaben["erscheinungsjahr"],
                buch.sprache?.let(::spracheText),
            )
            if (zeilen.isNotEmpty()) Hinweis(zeilen.joinToString(" · "))
            buch.isbn?.let { Text("ISBN $it") }
            Hinweis(ortText(buch.standort))
            buch.status?.let { Text("Status: ${statusText(it)}") }
            buch.paket?.let { Text("Paket: $it") }
            buch.angenommen?.let { Text(if (it) "Ankauf: angenommen" else "Ankauf: abgelehnt") }
            buch.zustand?.let { Text("Zustand: $it") }
            if (buch.signiert == true) Text("Signiert")
            buch.widmung?.let { Text("Widmung: $it") }
            for ((feld, wert) in buch.korrekturen) {
                val gezeigt = if (feld == "originalsprache" && wert.isNotEmpty()) spracheText(wert) else wert
                Text("${feldText(feld)}: ${gezeigt.ifEmpty { "leer" }}")
            }
            Text(
                when {
                    buch.bestaetigt -> "Ausgabe bestätigt"
                    buch.ausgabeOffen && buch.erkennung == "sicher" -> "Ausgabe offen"
                    buch.erkennung == "sicher" -> "Sicher erkannt"
                    buch.erkennung == "unsicher" -> "Unsicher erkannt"
                    else -> "Unlesbar"
                },
            )
            if (buch.ausstehend) Hinweis("Eigene Eingaben warten noch auf den Versand.")
            nachfoto()

            if (buch.getrennt) {
                Hinweis("Als zwei Bücher gemeldet. Das zweite erscheint nach dem nächsten Lauf am Server.")
            }
            if (buch.umgestellt != null) {
                Karte {
                    Text("Umgestellt", style = MaterialTheme.typography.titleMedium)
                    UmstellungInhalt(modell, buch)
                }
            }

            if (hindernis != null) {
                Karte {
                    // Ein vorgemerktes Buch hat den Knopf schon in der Karte darunter.
                    val entscheiden = { dialog = BuchDialog.ENTSCHEIDEN }.takeIf { !buch.vorgemerkt }
                    HindernisInhalt(stand, hindernis, entscheiden) { dialog = BuchDialog.TITEL }
                }
            }

            if (buch.vorgemerkt) {
                Karte {
                    Warnung("Vorgemerkt und gesperrt: in keiner Liste und keinem Paket.")
                    for (g in besonders?.gruende.orEmpty()) {
                        Text("${wertText(g.art_des_werts)}: ${g.grund ?: "ohne Angabe"}")
                    }
                    buch.entscheidung?.let { Text("Entscheidung: ${entscheidungText(it)}") }
                    Button({ dialog = BuchDialog.ENTSCHEIDEN }) {
                        Text(if (buch.entscheidung == null) "Entscheiden" else "Neu entscheiden")
                    }
                }
            }

            if (!buch.bestaetigt && (buch.ausgabe != null || buch.vorschlaege.isNotEmpty())) {
                Ausgabenwahl(modell, buch)
            }

            Ueberschrift("Bearbeiten")
            Reihe {
                OutlinedButton({ dialog = BuchDialog.KORRIGIEREN }) { Text("Korrigieren") }
                OutlinedButton({ modell.oeffne(Seite.Isbn(exemplar)) }) { Text("ISBN scannen") }
                OutlinedButton({ dialog = BuchDialog.VORMERKEN }) { Text("Vormerken") }
                OutlinedButton({ dialog = BuchDialog.STATUS }) { Text("Status") }
                OutlinedButton({ dialog = BuchDialog.STANDORT }) { Text("Standort ändern") }
                if (zumAufloesen) {
                    OutlinedButton(
                        { dialog = BuchDialog.PAKET },
                        // Aus einem Paket nehmen geht auch bei gesperrten Büchern.
                        enabled = !buch.vorgemerkt || buch.paket != null,
                    ) { Text("Paket") }
                }
                OutlinedButton({ modell.oeffne(Seite.Einzelbuch(exemplar)) }) { Text("Nachscannen") }
            }
            if (zumAufloesen && !buch.vorgemerkt && buch.isbn != null) Ankauf(modell, exemplar, buch.angenommen)
        }
    }
    val schliessen = { dialog = null }
    when (dialog) {
        BuchDialog.KORRIGIEREN -> buch?.let { Korrigieren(modell, it, schliessen) }
        BuchDialog.TITEL -> stand.zumKorrigieren(exemplar)?.let { Korrigieren(modell, it, schliessen, "titel") }
        BuchDialog.VORMERKEN -> Vormerken(modell, exemplar, schliessen)
        BuchDialog.STATUS -> buch?.let { Status(modell, it, zumAufloesen, schliessen) }
        BuchDialog.STANDORT -> buch?.let {
            StandortVonHand(it.standort, schliessen, "Standort ändern") { neu ->
                modell.gib(Eingabe.StandortGeaendert(exemplar, neu))
                schliessen()
            }
        }
        BuchDialog.PAKET -> buch?.let { Paket(modell, stand, it, schliessen) }
        BuchDialog.ENTSCHEIDEN -> Entscheiden(modell, stand, exemplar, schliessen)
        null -> {}
    }
}

@Composable
fun Ankauf(modell: AppModell, exemplar: String, angenommen: Boolean?) {
    Hinweis("Ergebnis beim Ankäufer" + (angenommen?.let { if (it) ": angenommen" else ": abgelehnt" } ?: ""))
    Reihe {
        OutlinedButton({ modell.gib(Eingabe.AnkaufGemeldet(exemplar, true)) }, enabled = angenommen != true) {
            Text("Angenommen")
        }
        OutlinedButton({ modell.gib(Eingabe.AnkaufGemeldet(exemplar, false)) }, enabled = angenommen != false) {
            Text("Nicht angenommen")
        }
    }
}
