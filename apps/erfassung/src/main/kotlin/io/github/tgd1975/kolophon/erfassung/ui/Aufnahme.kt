package io.github.tgd1975.kolophon.erfassung.ui

import io.github.tgd1975.kolophon.erfassung.fach.OffeneAufnahme
import androidx.compose.foundation.Canvas
import androidx.compose.foundation.gestures.detectTapGestures
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.BoxWithConstraints
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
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
import androidx.compose.runtime.staticCompositionLocalOf
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.input.pointer.pointerInput
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.unit.dp
import io.github.tgd1975.kolophon.api.Standort
import io.github.tgd1975.kolophon.api.Eingabe
import io.github.tgd1975.kolophon.api.Isbn
import io.github.tgd1975.kolophon.api.Punkt
import io.github.tgd1975.kolophon.api.Werte
import io.github.tgd1975.kolophon.api.bereinigt
import io.github.tgd1975.kolophon.erfassung.daten.BildZeile
import io.github.tgd1975.kolophon.erfassung.fach.Bodenstand
import io.github.tgd1975.kolophon.erfassung.fach.OffenesRohbild
import io.github.tgd1975.kolophon.kamera.Ausloeser
import io.github.tgd1975.kolophon.kamera.Codeart
import io.github.tgd1975.kolophon.kamera.Gueteproblem
import io.github.tgd1975.kolophon.kamera.Kameravorschau

/** Die Vorschau der Aufnahmeseiten; ein Test setzt eine ein, die Codes von Hand liefert. */
internal val LocalVorschau =
    staticCompositionLocalOf<@Composable (Ausloeser?, Codeart?, (String) -> Unit, () -> Unit) -> Unit> {
        { ausloeser, codes, beiCode, beiFehler ->
            MitKamera(Modifier.fillMaxSize()) {
                Kameravorschau(Modifier.fillMaxSize(), ausloeser, codes, beiCode, beiFehler)
            }
        }
    }

/** Vorschau oben, Bedienung unten; die Bedienung scrollt, wenn die Schrift groß ist. */
@Composable
private fun Kameraseite(
    ausloeser: Ausloeser?,
    codes: Codeart? = null,
    beiCode: (String) -> Unit = {},
    unten: @Composable () -> Unit,
) {
    var ohneKamera by remember { mutableStateOf(false) }
    BoxWithConstraints(Modifier.fillMaxSize()) {
        val hoechstens = maxHeight * 0.55f
        Column(Modifier.fillMaxSize()) {
            val vorschau = LocalVorschau.current
            Box(Modifier.weight(1f).fillMaxWidth()) { vorschau(ausloeser, codes, beiCode) { ohneKamera = true } }
            Column(
                Modifier.heightIn(max = hoechstens).verticalScroll(rememberScrollState())
                    .padding(horizontal = 16.dp, vertical = 8.dp),
                verticalArrangement = Arrangement.spacedBy(8.dp),
            ) {
                if (ohneKamera) Warnung("Die Kamera ist nicht verfügbar.")
                unten()
            }
        }
    }
}

/** Das letzte Bild mit Hinweisen. Ein Hinweis sperrt nie. */
@Composable
private fun LetztesBild(modell: AppModell, stand: Stand) {
    val zuletzt = modell.zuletzt ?: return
    val bild = stand.bilder.firstOrNull { it.id == zuletzt.bild } ?: return
    Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(8.dp)) {
        DateiBild(bild.vorschau, "Letztes Foto", Modifier.size(72.dp))
        Column(Modifier.weight(1f)) {
            if (zuletzt.probleme.isEmpty()) Text("Gespeichert")
            for (problem in zuletzt.probleme) {
                Warnung(
                    when (problem) {
                        Gueteproblem.UNSCHARF -> "Vielleicht unscharf. Noch einmal?"
                        Gueteproblem.ZU_DUNKEL -> "Ziemlich dunkel. Noch einmal?"
                    },
                )
            }
            TextButton({ modell.oeffne(Seite.Markieren(bild.id)) }) { Text("Im Foto vormerken") }
        }
    }
}

/**
 * Wählt beim Öffnen der Seite die Aufnahme; ist sie abgeschlossen, wird neu gewählt. Liefert das
 * offene Buch, solange nach ihm gefragt wird.
 */
@Composable
private fun waehleBeimOeffnen(modell: AppModell, stand: Stand, hier: Seite): OffeneAufnahme? {
    var frage by remember { mutableStateOf<OffeneAufnahme?>(null) }
    val ziel = modell.ziel(hier)
    val zu = ziel != null && stand.aufnahmen.any { it.id == ziel && it.abgeschlossen != null }
    LaunchedEffect(ziel, zu, modell.loestAus) {
        // Solange die Kamera auslöst, steht nicht fest, was offen ist.
        if (zu) modell.vergissZiel(hier)
        else if (ziel == null && !modell.loestAus) frage = modell.oeffneAufnahme(hier)
    }
    return frage.takeIf { ziel == null }
}

/** Vor dem ersten Foto: Gehört es zum noch offenen Buch oder ist es ein neues? */
@Composable
private fun OffenesBuch(modell: AppModell, stand: Stand, buch: OffeneAufnahme, beiWeiter: () -> Unit, beiNeu: () -> Unit) {
    val bilder = stand.bilderVon(buch.id)
    val wartend = stand.wartendeRohbilder(buch.id)
    Blatt {
        Warnung("Dieses Buch ist noch offen.")
        val vorschau = bilder.firstOrNull()?.vorschau
            ?: wartend.firstOrNull()?.let { modell.dateien.rohbild(it.bild).path }
        vorschau?.let { DateiBild(it, "Das offene Buch", Modifier.height(200.dp)) }
        Hinweis("${ortText(buch.standort)} · ${anzahl(bilder.size + wartend.size, "Foto", "Fotos")}")
        GrosserKnopf("Weiter mit diesem Buch", beiKlick = beiWeiter)
        OutlinedButton(beiNeu, Modifier.fillMaxWidth()) { Text("Neues Buch") }
    }
}

/** Vor dem Verwerfen: Mit den Fotos ginge auch eine Vormerkung darin verloren. */
@Composable
fun VormerkungsWarnung(stand: Stand, bilder: List<BildZeile>) {
    if (bilder.any { it.id in stand.markiert }) {
        Warnung("In einem dieser Fotos ist ein Buch vorgemerkt. Mit dem Verwerfen geht die Vormerkung verloren.")
    }
}

/** Fotos, die noch nicht eingetragen sind, halten den Abschluss auf. */
@Composable
private fun WartendeFotos(modell: AppModell, offene: List<OffenesRohbild>, dann: String) {
    if (offene.isEmpty() || modell.inArbeit > 0) return
    if (offene.any { !it.lesbar }) {
        Warnung("Ein Foto lässt sich nicht lesen. Erst wenn in der Warteschlange darüber entschieden ist, $dann.")
        OutlinedButton({ modell.oeffne(Seite.Warteschlange) }) { Text("Zur Warteschlange") }
    } else {
        val wie = if (offene.size == 1) "Ein Foto ist" else "${offene.size} Fotos sind"
        Warnung("$wie noch nicht eingetragen. Erst dann $dann.")
        OutlinedButton({ modell.trageNach() }) { Text("Erneut versuchen") }
    }
}

/** Der Auslöser ist kurz gesperrt, bis die Kamera das Bild geliefert hat, nicht bis es gespeichert ist. */
@Composable
private fun Ausloeseknopf(text: String, aktiv: Boolean = true, beiKlick: (fertig: () -> Unit) -> Unit) {
    var laeuft by remember { mutableStateOf(false) }
    GrosserKnopf(text, aktiv = aktiv && !laeuft) {
        laeuft = true
        beiKlick { laeuft = false }
    }
}

@Composable
private fun Fusszeile(modell: AppModell, stand: Stand) {
    modell.meldung?.let { Warnung(it) }
    if (stand.neu > 0) Hinweis(anzahl(stand.neu, "neue Rückmeldung", "neue Rückmeldungen"))
}

@Composable
fun Regalfoto(modell: AppModell, stand: Stand) {
    val ausloeser = remember { Ausloeser() }
    var aufgenommen by rememberSaveable { mutableStateOf(0) }
    val standort = modell.verbindung.standort ?: return
    Kameraseite(ausloeser) {
        Text("${ortText(standort)} · ${anzahl(aufgenommen, "Foto", "Fotos")}")
        LetztesBild(modell, stand)
        Fusszeile(modell, stand)
        if (modell.inArbeit > 0) Hinweis("Wird gespeichert …")
        Ausloeseknopf("Foto aufnehmen") { fertig ->
            modell.meldung = null
            modell.nimmAuf(ausloeser::loeseAus, "regalfoto") { gelungen ->
                if (gelungen) aufgenommen++
                fertig()
            }
        }
    }
}

@Composable
fun Kasten(modell: AppModell, stand: Stand) {
    val ausloeser = remember { Ausloeser() }
    var verwerfen by remember { mutableStateOf(false) }
    waehleBeimOeffnen(modell, stand, Seite.Kasten)
    val ziel = modell.ziel(Seite.Kasten)
    val offen = stand.aufnahmen.firstOrNull { it.id == ziel && it.abgeschlossen == null }
    val bilder = offen?.let { stand.bilderVon(it.id) }.orEmpty()
    val wartend = stand.wartendeRohbilder(ziel)
    val kasten = offen?.let { modell.standortVon(it.standort).kasten }
        ?: wartend.firstNotNullOfOrNull { it.auftrag?.standort?.kasten }
        ?: modell.verbindung.standort?.kasten ?: return
    // Die Grenze kommt vom Server und liegt seit dem Verbinden am Handy.
    val hoechstens = stand.info?.grenzen?.bilder_je_aufnahme
    val voll = hoechstens != null && bilder.size + maxOf(wartend.size, modell.inArbeit) >= hoechstens
    // Solange ein Foto unterwegs ist, stünde nicht fest, zu welchem Boden es gehört.
    val ruhig = !modell.loestAus && modell.inArbeit == 0 && wartend.isEmpty()
    Kameraseite(ausloeser) {
        if (ziel == null) return@Kameraseite
        Text("Kasten $kasten · ${anzahl(bilder.size, "Foto", "Fotos")}", style = MaterialTheme.typography.titleLarge)
        if (offen != null && kasten != modell.verbindung.standort?.kasten) {
            Warnung("Dieser Kasten ist noch offen. Erst abschließen, dann beginnt der nächste.")
        }
        Hinweis("Von oben nach unten, Boden für Boden. Auf jedem Foto nur ein Boden, die Fotos überlappen sich.")
        val stelle = offen?.let { stand.bodenstand(it.id) } ?: Bodenstand(1, 0)
        // Bei großer Schrift rutscht der Knopf unter die Anzeige.
        FlowRow(
            Modifier.fillMaxWidth(),
            horizontalArrangement = Arrangement.SpaceBetween,
            itemVerticalAlignment = Alignment.CenterVertically,
        ) {
            Text(
                "Boden ${stelle.boden} · ${anzahl(stelle.fotos, "Foto", "Fotos")}",
                style = MaterialTheme.typography.titleMedium,
            )
            if (offen != null && offen.id in stand.bodenWartet) {
                OutlinedButton({ modell.nimmBodenwechselZurueck(offen.id) }, enabled = ruhig) { Text("Zurücknehmen") }
            } else {
                OutlinedButton(
                    { offen?.let { modell.naechsterBoden(it.id) } },
                    // Ein Boden ohne Foto lässt sich nicht mitteilen.
                    enabled = ruhig && offen != null && bilder.isNotEmpty(),
                ) { Text("Nächster Boden") }
            }
        }
        LetztesBild(modell, stand)
        Fusszeile(modell, stand)
        if (voll) Warnung("Mehr als $hoechstens Fotos nimmt der Server je Aufnahme nicht. Bitte abschließen.")
        Ausloeseknopf("Foto aufnehmen", aktiv = !voll) { fertig ->
            modell.meldung = null
            modell.nimmAuf(ausloeser::loeseAus, "kasten") { fertig() }
        }
        if (modell.inArbeit > 0) Hinweis("Wird gespeichert …")
        WartendeFotos(modell, wartend, "lässt sich der Kasten abschließen")
        Reihe {
            Button(
                { offen?.let { modell.schliesse(it.id) { modell.zurueck() } } },
                enabled = bilder.isNotEmpty() && !modell.loestAus && modell.inArbeit == 0 && wartend.isEmpty(),
            ) { Text("Kasten abschließen") }
            TextButton({ verwerfen = true }, enabled = offen != null && !modell.loestAus && modell.inArbeit == 0) {
                Text("Verwerfen")
            }
        }
    }
    if (verwerfen && offen != null) {
        Frage("Kasten verwerfen?", "Verwerfen", { verwerfen = false }, {
            verwerfen = false
            if (modell.verwerfe(offen.id)) modell.zurueck()
        }) {
            Text("${anzahl(bilder.size + wartend.size, "Foto wird", "Fotos werden")} vom Handy gelöscht.")
            VormerkungsWarnung(stand, bilder)
        }
    }
}

@Composable
fun Einzelbuch(modell: AppModell, stand: Stand, hier: Seite.Einzelbuch) {
    val exemplar = hier.exemplar
    val ausloeser = remember { Ausloeser() }
    var eingeben by remember { mutableStateOf(false) }
    var verwerfen by remember { mutableStateOf(false) }
    val frage = waehleBeimOeffnen(modell, stand, hier)
    val ziel = modell.ziel(hier)
    // Beides gehört zu einem Buch: Mit einer anderen Wahl beginnt es leer, ein Drehen ändert nichts.
    var seite by rememberSaveable(ziel) { mutableStateOf("vorderseite") }
    var barcode by rememberSaveable(ziel) { mutableStateOf<String?>(null) }
    val offen = stand.aufnahmen.firstOrNull { it.id == ziel && it.abgeschlossen == null }
    val bilder = offen?.let { stand.bilderVon(it.id) }.orEmpty()
    val fertigeSeiten = bilder.mapNotNull { it.seite }.toSet()
    val wartend = stand.wartendeRohbilder(ziel)
    val ort = offen?.let { modell.standortVon(it.standort) }
        ?: wartend.firstNotNullOfOrNull { it.auftrag?.standort }
        ?: exemplar?.let { stand.buecher[it]?.standort }
        ?: modell.verbindung.standort

    // Der Barcode liegt sofort am Handy, nicht erst beim Abschluss; ein ersetztes Foto bekommt ihn wieder.
    val gespeichert = bilder.firstNotNullOfOrNull { it.barcode }
    LaunchedEffect(ziel, gespeichert) { if (barcode == null) barcode = gespeichert }
    LaunchedEffect(ziel, barcode, bilder.map { it.id }) {
        val neu = barcode
        if (neu != null && offen != null && bilder.isNotEmpty()) modell.merkeBarcode(offen.id, neu)
    }

    fun naechste() {
        val folge = Werte.SEITEN.take(3)
        seite = folge.firstOrNull { it != seite && it !in fertigeSeiten } ?: seite
    }

    if (frage != null) {
        OffenesBuch(modell, stand, frage, { modell.waehle(hier, frage.id) }, { modell.neueAufnahme(hier) })
        return
    }

    Kameraseite(ausloeser, Codeart.STRICHCODE, { code ->
        // Der Barcode eines Buchs beginnt mit 978 oder 979; andere Aufkleber überschreiben ihn nicht.
        if (Werte.BARCODE.matches(code) && (barcode == null || Isbn.lese(code) != null)) barcode = code
    }) {
        if (ziel == null) return@Kameraseite
        if (exemplar != null) Hinweis("Nachscan: ${stand.buecher[exemplar]?.titel ?: "erfasstes Buch"}")
        ort?.let { Text(ortText(it)) }
        Marken(Werte.SEITEN, seite, { if (it in fertigeSeiten) "✓ ${seiteText(it)}" else seiteText(it) }) { seite = it }
        Row(verticalAlignment = Alignment.CenterVertically) {
            Text(barcode?.let { "Barcode: $it" } ?: "Barcode: ins Bild halten", Modifier.weight(1f))
            TextButton({ eingeben = true }) { Text("Eingeben") }
        }
        LetztesBild(modell, stand)
        Fusszeile(modell, stand)
        Ausloeseknopf("${seiteText(seite)} aufnehmen", aktiv = ort != null) { fertig ->
            modell.meldung = null
            modell.nimmAuf(ausloeser::loeseAus, "buch", seite, exemplar, ort) { gelungen ->
                if (gelungen) naechste()
                fertig()
            }
        }
        WartendeFotos(modell, wartend, "ist das Buch fertig")
        Reihe {
            Button(
                { offen?.let { modell.schliesse(it.id, barcode) { modell.zurueck() } } },
                enabled = bilder.isNotEmpty() && !modell.loestAus && modell.inArbeit == 0 && wartend.isEmpty(),
            ) { Text("Buch fertig") }
            TextButton({ verwerfen = true }, enabled = offen != null && !modell.loestAus && modell.inArbeit == 0) {
                Text("Verwerfen")
            }
        }
        Hinweis("Fehlende Seiten lassen sich weglassen. Das Impressum hilft bei Büchern ohne ISBN.")
    }
    if (eingeben) {
        var text by remember { mutableStateOf(barcode.orEmpty()) }
        val ziffern = text.filter { it in '0'..'9' }
        Frage("Barcode eingeben", "Übernehmen", { eingeben = false }, {
            barcode = ziffern
            eingeben = false
        }, jaMoeglich = Werte.BARCODE.matches(ziffern)) {
            OutlinedTextField(text, { text = it }, label = { Text("8 bis 14 Ziffern") }, keyboardOptions = Tastatur.ZAHL)
        }
    }
    if (verwerfen && offen != null) {
        Frage("Buch verwerfen?", "Verwerfen", { verwerfen = false }, {
            verwerfen = false
            if (modell.verwerfe(offen.id)) modell.neueAufnahme(hier)
        }) {
            Text("Die Fotos dieses Buchs werden vom Handy gelöscht.")
            VormerkungsWarnung(stand, bilder)
        }
    }
}

/** Ein Tipp auf das Buch im eigenen Foto merkt es vor. */
@Composable
fun Markieren(modell: AppModell, stand: Stand, bildId: String) {
    val bild = stand.bilder.firstOrNull { it.id == bildId }
    var punkt by remember { mutableStateOf<Punkt?>(null) }
    var art by rememberSaveable { mutableStateOf("unbestimmt") }
    var grund by rememberSaveable { mutableStateOf("") }

    fun merke(wo: Punkt?) {
        modell.gib(Eingabe.Vorgemerkt(bild = bildId, punkt = wo, artDesWerts = art, grund = bereinigt(grund)))
        modell.zurueck()
    }

    Blatt {
        if (bild == null) {
            Hinweis("Dieses Foto ist nicht mehr am Handy.")
            return@Blatt
        }
        Hinweis("Auf das Buch im Foto tippen, das zurückgehalten werden soll.")
        Antippbild(bild.vorschau, punkt) { punkt = it }
        Ueberschrift("Art des Werts")
        Marken(Werte.WERTARTEN, art, ::wertText) { art = it }
        OutlinedTextField(grund, { grund = it }, Modifier.fillMaxWidth(), label = { Text("Grund (freiwillig)") })
        GrosserKnopf("Dieses Buch vormerken", aktiv = punkt != null) { merke(punkt) }
        OutlinedButton({ merke(null) }, Modifier.fillMaxWidth()) { Text("Alle Bücher des Fotos vormerken") }
    }
}

/** Das Bild in seinem Seitenverhältnis; der Punkt zählt von links oben als Anteil. */
@Composable
private fun Antippbild(pfad: String, punkt: Punkt?, beiPunkt: (Punkt) -> Unit) {
    val verhaeltnis = remember(pfad) { seitenverhaeltnis(pfad) }
    Box(Modifier.fillMaxWidth().seitenverhaeltnisVon(verhaeltnis)) {
        // Bildschirmfüllend: Hier muss man die Bücher erkennen.
        DateiBild(pfad, "Foto zum Antippen", Modifier.fillMaxSize(), KANTE_MAX)
        Canvas(
            Modifier
                .fillMaxSize()
                .semantics { contentDescription = "Stelle im Foto wählen" }
                .pointerInput(pfad) {
                    detectTapGestures { ort ->
                        beiPunkt(
                            Punkt(
                                (ort.x / size.width).coerceIn(0f, 1f).toDouble(),
                                (ort.y / size.height).coerceIn(0f, 1f).toDouble(),
                            ),
                        )
                    }
                },
        ) {
            punkt?.let {
                val mitte = Offset((it.x * size.width).toFloat(), (it.y * size.height).toFloat())
                drawCircle(Color.Black, 22.dp.toPx(), mitte, style = Stroke(7.dp.toPx()))
                drawCircle(Color.Yellow, 22.dp.toPx(), mitte, style = Stroke(3.dp.toPx()))
            }
        }
    }
}

@Composable
fun IsbnScan(modell: AppModell, stand: Stand, exemplar: String?) {
    var gelesen by rememberSaveable { mutableStateOf<String?>(null) }
    var zuletzt by rememberSaveable { mutableStateOf<String?>(null) }
    var getippt by rememberSaveable { mutableStateOf("") }
    var anzahlNeu by rememberSaveable { mutableStateOf(0) }
    val standort = modell.verbindung.standort
    if (exemplar == null && standort == null) return

    fun uebernimm(isbn: String) {
        val ziel = if (exemplar == null) standort else null
        modell.gib(Eingabe.IsbnGescannt(isbn, exemplar, ziel))
        zuletzt = isbn
        gelesen = null
        getippt = ""
        anzahlNeu++
        if (exemplar != null) modell.zurueck()
    }

    Kameraseite(null, Codeart.STRICHCODE, { code ->
        val isbn = Isbn.lese(code)
        if (isbn != null && isbn != zuletzt) gelesen = isbn
    }) {
        Text(
            if (exemplar != null) "Zu: ${stand.buecher[exemplar]?.titel ?: "erfasstes Buch"}"
            else "${ortText(standort!!)} · ${anzahl(anzahlNeu, "ISBN", "ISBN")} übernommen",
        )
        val isbn = gelesen
        if (isbn == null) {
            Hinweis("Den Strichcode ins Bild halten.")
        } else {
            Text(isbn, style = MaterialTheme.typography.headlineSmall)
            GrosserKnopf("Übernehmen") { uebernimm(isbn) }
        }
        val eingegeben = Isbn.lese(getippt)
        OutlinedTextField(
            getippt, { getippt = it }, Modifier.fillMaxWidth(), label = { Text("ISBN eintippen") },
            singleLine = true, keyboardOptions = Tastatur.ZAHL,
        )
        if (getippt.length >= 10 && eingegeben == null) Warnung("Das ist keine gültige ISBN.")
        OutlinedButton({ eingegeben?.let(::uebernimm) }, enabled = eingegeben != null) { Text("Eingetippte übernehmen") }
    }
}
