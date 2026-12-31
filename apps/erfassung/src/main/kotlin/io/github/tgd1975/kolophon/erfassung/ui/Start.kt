package io.github.tgd1975.kolophon.erfassung.ui

import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.material3.Button
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.text.input.KeyboardCapitalization
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.text.input.PasswordVisualTransformation
import androidx.compose.ui.unit.dp
import io.github.tgd1975.kolophon.api.Standort
import io.github.tgd1975.kolophon.api.Werte
import io.github.tgd1975.kolophon.erfassung.abgleich.Lauf
import io.github.tgd1975.kolophon.erfassung.fach.Suche
import io.github.tgd1975.kolophon.erfassung.fach.einzigesSeinesBodens
import io.github.tgd1975.kolophon.kamera.Codeart
import io.github.tgd1975.kolophon.kamera.Kameravorschau

@Composable
fun Aufnehmen(modell: AppModell, stand: Stand, lauf: Lauf?) {
    var vonHand by rememberSaveable { mutableStateOf(false) }
    val verbindung = modell.verbindung
    val standort = verbindung.standort
    Blatt {
        if (verbindung.sammlung == null || !verbindung.hatSchluessel) {
            Karte {
                Text(
                    if (verbindung.sammlung == null) "Die App ist noch nicht eingerichtet."
                    else "Es fehlt ein Geräteschlüssel. Aufnahmen bleiben am Handy.",
                )
                Button({ modell.oeffne(Seite.Einrichtung) }) { Text("Einrichten") }
            }
        }
        if (verbindung.sammlung == null) return@Blatt
        SyncZeile(modell, stand, lauf)
        Karte {
            Ueberschrift("Standort")
            Text(standort?.let(::ortText) ?: "Noch kein Standort", style = MaterialTheme.typography.headlineSmall)
            Reihe {
                Button({ modell.oeffne(Seite.StandortScan) }) { Text("Etikett scannen") }
                OutlinedButton({ vonHand = true }) { Text("Von Hand") }
            }
        }
        if (standort == null) Hinweis("Zuerst den Standort setzen, dann geht es los.")
        GrosserKnopf("Regalfoto", aktiv = standort != null) { modell.oeffne(Seite.Regalfoto) }
        val kasten = stand.offene("kasten")
        GrosserKnopf(
            if (kasten == null) "Ganzer Kasten"
            else "Kasten fortsetzen (${anzahl(stand.bilderVon(kasten.id).size, "Foto", "Fotos")})",
            aktiv = standort != null,
        ) { modell.oeffne(Seite.Kasten) }
        GrosserKnopf("Einzelnes Buch", aktiv = standort != null) { modell.oeffne(Seite.Einzelbuch(null)) }
        GrosserKnopf("ISBN scannen", aktiv = standort != null) { modell.oeffne(Seite.Isbn(null)) }
    }
    if (vonHand) {
        StandortVonHand(standort, { vonHand = false }) {
            modell.setzeStandort(it)
            vonHand = false
        }
    }
}

/** Was wartet, was gestört ist und was neu gekommen ist. */
@Composable
private fun SyncZeile(modell: AppModell, stand: Stand, lauf: Lauf?) {
    val haengen = stand.festhaengende.size
    val aufnahmen = stand.wartendeAufnahmen.size - haengen
    val eingaben = stand.wartendeEingaben.size
    val unlesbar = stand.unlesbareRohbilder.size
    fun offene(art: String) = stand.aufnahmen.count { it.art == art && it.abgeschlossen == null }
    val buecher = offene("buch")
    val kaesten = offene("kasten")
    val fotos = stand.rohbilder.count { it.lesbar }
    val offen = listOfNotNull(
        anzahl(buecher, "Buch", "Bücher").takeIf { buecher > 0 },
        anzahl(kaesten, "Kasten", "Kästen").takeIf { kaesten > 0 },
        anzahl(fotos, "Foto", "Fotos").takeIf { fotos > 0 },
    )
    Karte(beiKlick = { modell.oeffne(Seite.Warteschlange) }) {
        if (aufnahmen > 0 || eingaben > 0) {
            Text("Wartet: ${anzahl(aufnahmen, "Aufnahme", "Aufnahmen")}, ${anzahl(eingaben, "Eingabe", "Eingaben")}")
        } else if (haengen == 0 && unlesbar == 0 && offen.isEmpty()) {
            Text("Alles gesendet")
        }
        if (offen.isNotEmpty()) Text("Noch offen: ${offen.joinToString(", ")}")
        if (haengen > 0) Warnung(anzahl(haengen, "Aufnahme wartet auf dich", "Aufnahmen warten auf dich"))
        if (unlesbar > 0) Warnung(anzahl(unlesbar, "Foto lässt sich nicht lesen", "Fotos lassen sich nicht lesen"))
        lauf?.ursache?.let { Warnung(ursacheText(it)) }
        if (stand.uhrAbweichung != null && lauf?.ursache != "zeit_falsch") {
            Warnung("Die Uhr des Handys weicht von der des Servers ab.")
        }
        if (modell.zuAlt(stand.info?.mindestversion_app)) Warnung("Diese App ist zu alt für den Server.")
        if (stand.abgelehnte.isNotEmpty()) {
            Warnung(anzahl(stand.abgelehnte.size, "Eingabe wurde abgelehnt", "Eingaben wurden abgelehnt"))
        }
    }
    if (stand.neu > 0) {
        TextButton({ modell.oeffne(Seite.Posteingang) }) {
            Text(anzahl(stand.neu, "neue Rückmeldung", "neue Rückmeldungen"))
        }
    }
}

@Composable
fun StandortVonHand(
    bisher: Standort?,
    beiAbbruch: () -> Unit,
    titel: String = "Standort von Hand",
    beiStandort: (Standort) -> Unit,
) {
    var kasten by remember { mutableStateOf(bisher?.kasten.orEmpty()) }
    var boden by remember { mutableStateOf(bisher?.boden.orEmpty()) }
    var reihe by remember { mutableStateOf(bisher?.reihe?.toString().orEmpty()) }
    val gueltig = Werte.CODE.matches(kasten.trim()) &&
        (boden.isBlank() || Werte.CODE.matches(boden.trim())) &&
        (reihe.isBlank() || reihe.trim().toIntOrNull() in 1..10)
    val gross = KeyboardOptions(capitalization = KeyboardCapitalization.Characters)
    Frage(
        titel, "Übernehmen", beiAbbruch,
        {
            beiStandort(
                Standort(kasten.trim(), boden.trim().ifEmpty { null }, reihe = reihe.trim().toIntOrNull()),
            )
        },
        jaMoeglich = gueltig,
    ) {
        OutlinedTextField(kasten, { kasten = it }, label = { Text("Kasten, etwa K03") }, keyboardOptions = gross)
        OutlinedTextField(boden, { boden = it }, label = { Text("Boden, etwa B2") }, keyboardOptions = gross)
        Hinweis("Boden frei lassen heißt: der ganze Kasten.")
        OutlinedTextField(
            reihe, { reihe = it }, label = { Text("Reihe, 1 ist vorne (freiwillig)") },
            keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Number),
        )
        if (kasten.isNotBlank() && !gueltig) Warnung("Nur Buchstaben ohne Umlaute, Ziffern, - und _; Reihe 1 bis 10.")
    }
}

/** Die Kamera beim Standort-Scan; in Tests durch einen Ersatz, der Codes liefert. */
@Composable
private fun ScanVorschau(beiCode: (String) -> Unit, beiFehler: () -> Unit) {
    Kameravorschau(Modifier.fillMaxSize(), codes = Codeart.QR, beiFehler = beiFehler, beiCode = beiCode)
}

@Composable
fun StandortScan(
    modell: AppModell,
    vorschau: @Composable (beiCode: (String) -> Unit, beiFehler: () -> Unit) -> Unit = { code, fehler ->
        ScanVorschau(code, fehler)
    },
) {
    var suche by remember { mutableStateOf(Suche()) }
    var vonHand by rememberSaveable { mutableStateOf(false) }
    var ohneKamera by remember { mutableStateOf(false) }
    val aktiv = modell.verbindung.sammlung

    fun weiter(neu: Suche) {
        val vorher = suche
        suche = neu
        val standort = neu.gewaehlt
        if (standort != null && vorher.gewaehlt == null) {
            modell.setzeStandort(standort)
            modell.zurueck()
        }
    }

    Column(Modifier.fillMaxSize()) {
        MitKamera(Modifier.weight(1f).fillMaxWidth()) {
            vorschau({ text -> if (!vonHand) weiter(suche.lies(text, aktiv?.kennung)) }, { ohneKamera = true })
        }
        Column(Modifier.padding(16.dp)) {
            when {
                ohneKamera -> Warnung("Die Kamera ist nicht verfügbar.")
                suche.unbekannt -> Warnung("Das ist kein Standort-Etikett.")
                else -> Text("Das QR-Etikett am Regalboden oder Kasten ins Bild halten.")
            }
            OutlinedButton({ vonHand = true }) { Text("Von Hand eingeben") }
        }
    }
    suche.frage?.let { scan ->
        Frage("Andere Sammlung", "Trotzdem verwenden", { weiter(suche.lehneAb()) }, { weiter(suche.stimmeZu()) }) {
            Text("Das Etikett gehört zur Sammlung „${scan.sammlung}“.")
            Text("Aktiv ist „${aktiv?.name}“ (${aktiv?.kennung}).")
            Text("${ortText(scan.standort)} trotzdem für „${aktiv?.name}“ verwenden?")
        }
    }
    if (vonHand) {
        StandortVonHand(modell.verbindung.standort, { vonHand = false }) {
            modell.setzeStandort(it)
            vonHand = false
            modell.zurueck()
        }
    }
}

@Composable
fun Einrichtung(modell: AppModell, stand: Stand) {
    val verbindung = modell.verbindung
    var adresse by rememberSaveable { mutableStateOf(verbindung.adresse?.text ?: "http://127.0.0.1:8000") }
    // Der Schlüssel kommt bewusst nicht in den gespeicherten Zustand der Seite.
    var schluessel by remember { mutableStateOf("") }
    // Erst nach dem Erfolg leeren, damit man ihn nach einem Fehler nicht neu eintippen muss.
    LaunchedEffect(modell.verbindet) {
        if (!modell.verbindet && modell.verbindungsFehler == null) schluessel = ""
    }
    Blatt {
        Hinweis(
            "Adresse und Geräteschlüssel kommen vom Rechner. Über USB: http://127.0.0.1:8000 " +
                "(mit adb reverse). Im WLAN nur https://.",
        )
        OutlinedTextField(
            adresse, { adresse = it }, Modifier.fillMaxWidth(), label = { Text("Adresse") }, singleLine = true,
            keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Uri, autoCorrectEnabled = false),
        )
        OutlinedTextField(
            schluessel, { schluessel = it }, Modifier.fillMaxWidth(), label = { Text("Geräteschlüssel") },
            singleLine = true, visualTransformation = PasswordVisualTransformation(),
            keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Password, autoCorrectEnabled = false),
        )
        if (verbindung.hatSchluessel) {
            Hinweis(
                "Ein Schlüssel ist gespeichert. Leer lassen, um ihn zu behalten. Eine andere Adresse löscht ihn.",
            )
        }
        GrosserKnopf(if (modell.verbindet) "Verbinde …" else "Verbinden", aktiv = !modell.verbindet) {
            modell.verbinde(adresse, schluessel)
        }
        modell.verbindungsFehler?.let { Warnung(it) }
        val sammlung = verbindung.sammlung
        if (sammlung != null && verbindung.hatSchluessel) {
            Karte {
                Ueberschrift("Verbunden")
                Text("Sammlung: ${sammlung.name} (${sammlung.kennung})")
                Text("Zweck: ${if (sammlung.zumAufloesen) "auflösen" else "Bibliothek"}")
                stand.info?.let { Text("Server: ${it.backend} ${it.version}") }
                stand.erreicht?.let { Text("Zuletzt erreicht: ${datumText(it)}") }
            }
            val offen = stand.wartendeAufnahmen.size + stand.wartendeEingaben.size
            if (offen > 0) {
                Hinweis(
                    "In „${sammlung.name}“ sind noch $offen Einträge nicht gesendet. " +
                        "Bei einem Wechsel der Sammlung bleiben sie am Handy.",
                )
            }
        }
        Hinweis("Kennung dieses Geräts: ${modell.geraet}")
    }
}

@Composable
fun Warteschlange(modell: AppModell, stand: Stand, lauf: Lauf?) {
    var weg by remember { mutableStateOf<String?>(null) }
    var ohne by remember { mutableStateOf<String?>(null) }
    var foto by remember { mutableStateOf<String?>(null) }
    Blatt {
        GrosserKnopf("Jetzt abgleichen") { modell.gleicheAb() }
        lauf?.ursache?.let { Warnung(ursacheText(it)) } ?: lauf?.let { Hinweis("Der letzte Abgleich war vollständig.") }
        stand.erreicht?.let { Hinweis("Server zuletzt erreicht: ${datumText(it)}") }
        for (roh in stand.unlesbareRohbilder) {
            Karte {
                Warnung("Dieses Foto lässt sich nicht lesen.")
                DateiBild(
                    modell.dateien.rohbild(roh.bild).path, "Das Foto, das sich nicht lesen lässt",
                    Modifier.height(120.dp),
                )
                roh.auftrag?.let { Hinweis("${artText(it.art)} · ${datumText(it.wand)}") }
                Hinweis("Es bleibt am Handy, bis du entscheidest.")
                Reihe {
                    if (roh.auftrag != null) {
                        Button({ modell.nochEinmal(roh.bild) }) { Text("Erneut versuchen") }
                    }
                    TextButton({ foto = roh.bild }) { Text("Verwerfen") }
                }
            }
        }
        // Sie stehen auf der Startseite unter „Noch offen“ und sind noch in keiner Aufnahme zu sehen.
        val fotos = stand.rohbilder.count { it.lesbar }
        if (fotos > 0) Text("Fotos, die noch eingetragen werden: $fotos")
        val aufnahmen = stand.wartendeAufnahmen
        Ueberschrift("Aufnahmen (${aufnahmen.size})")
        for (a in aufnahmen) {
            val bilder = stand.bilderVon(a.id)
            Karte {
                Text("${artText(a.art)} · ${anzahl(bilder.size, "Foto", "Fotos")}")
                Hinweis(
                    "${datumText(a.begonnen.wand)} · " +
                        "${bilder.count { it.hochgeladen }} von ${bilder.size} übertragen",
                )
                a.grund?.let { Warnung(ursacheText(it)) }
                val abgelehnt = bilder.firstOrNull { it.id == stand.abgelehnteBilder[a.id] }
                if (abgelehnt != null) {
                    DateiBild(abgelehnt.vorschau, "Das Foto, das der Server nicht nimmt", Modifier.height(120.dp))
                    if (bilder.size > 1) OutlinedButton({ ohne = a.id }) { Text("Ohne dieses Foto abschließen") }
                }
                if (a.endgueltig) {
                    Hinweis("Wird nicht von selbst wiederholt. Die Fotos bleiben am Handy.")
                    Reihe {
                        Button({ modell.erneut(a.id) }) { Text("Erneut versuchen") }
                        TextButton({ weg = a.id }) { Text("Verwerfen") }
                    }
                }
            }
        }
        val offen = stand.aufnahmen.filter { it.abgeschlossen == null }
        for (a in offen) {
            val bilder = stand.bilderVon(a.id)
            val buch = a.art == "buch"
            Karte {
                Text("Angefangen: ${artText(a.art)} · ${anzahl(bilder.size, "Foto", "Fotos")}")
                if (buch) {
                    // Damit man unter mehreren offenen Büchern das richtige findet.
                    Hinweis(datumText(a.begonnen.wand))
                    bilder.firstOrNull()?.let { DateiBild(it.vorschau, "Das angefangene Buch", Modifier.height(120.dp)) }
                }
                Reihe {
                    if (buch) Button({ modell.oeffne(Seite.Einzelbuch(a.exemplar, a.id)) }) { Text("Fertigstellen") }
                    TextButton({ weg = a.id }) { Text("Verwerfen") }
                }
            }
        }
        Ueberschrift("Eingaben (${stand.wartendeEingaben.size})")
        for (e in stand.wartendeEingaben) {
            Karte {
                Text("${eingabeText(e.art)} · ${datumText(e.zeit.wand)}")
                e.grund?.let { Warnung(ursacheText(it)) }
            }
        }
        if (stand.abgelehnte.isNotEmpty()) Ueberschrift("Abgelehnt")
        for (e in stand.abgelehnte) {
            Karte {
                Text("${eingabeText(e.art)} · ${datumText(e.zeit.wand)}")
                Warnung(ursacheText(e.grund ?: "schema"))
                TextButton({ modell.vergiss(e.kennung) }) { Text("Ausblenden") }
            }
        }
    }
    ohne?.let { id ->
        Frage("Ohne dieses Foto?", "Weglassen", { ohne = null }, {
            modell.lasseWeg(id)
            ohne = null
        }) {
            Text("Das Foto wird vom Handy gelöscht, die übrigen werden gesendet.")
            val bild = stand.abgelehnteBilder[id]
            val wechsel = stand.bodenwechsel.filterValues { it == id }.keys
            val kasten = stand.aufnahmen.any { it.id == id && it.art == "kasten" }
            if (kasten && bild != null && einzigesSeinesBodens(stand.bilderVon(id).map { it.id }, wechsel, bild)) {
                Warnung("Damit fehlt ein Boden, die Böden darunter rücken auf. Besser den Kasten neu aufnehmen.")
            }
            if (stand.abgelehnteBilder[id] in stand.markiert) {
                Warnung("In diesem Foto ist ein Buch vorgemerkt. Die Vormerkung geht damit verloren.")
            }
        }
    }
    foto?.let { bild ->
        Frage("Foto verwerfen?", "Verwerfen", { foto = null }, {
            modell.verwerfeRohbild(bild)
            foto = null
        }) {
            Text("Das Foto wird vom Handy gelöscht.")
        }
    }
    weg?.let { id ->
        Frage("Aufnahme verwerfen?", "Verwerfen", { weg = null }, {
            modell.verwerfe(id)
            weg = null
        }) {
            Text("Die Fotos dieser Aufnahme werden vom Handy gelöscht.")
            VormerkungsWarnung(stand, stand.bilderVon(id))
        }
    }
}
