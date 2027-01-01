package io.github.tgd1975.kolophon.erfassung.ui

import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import io.github.tgd1975.kolophon.api.Eingabe
import io.github.tgd1975.kolophon.api.Isbn
import io.github.tgd1975.kolophon.api.Werte
import io.github.tgd1975.kolophon.api.bereinigt
import io.github.tgd1975.kolophon.erfassung.fach.anfangsstatus
import io.github.tgd1975.kolophon.erfassung.fach.gesperrteStatus
import io.github.tgd1975.kolophon.erfassung.fach.Buch
import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.JsonElement
import kotlinx.serialization.json.JsonNull
import kotlinx.serialization.json.JsonPrimitive

private val LISTEN = setOf("autoren", "uebersetzer", "illustratoren")
private val JAHRE = setOf("erscheinungsjahr", "druckjahr")
private val SPRACHEN = setOf("sprache", "originalsprache")

/** Der Wert für das Ereignis, oder null, wenn die Eingabe nicht zum Feld passt. */
fun feldwert(feld: String, text: String): JsonElement? {
    val rein = text.trim()
    return when {
        feld in LISTEN -> JsonArray(rein.lines().mapNotNull { bereinigt(it) }.take(100).map(::JsonPrimitive))
        feld == "signiert" -> when (rein) {
            "ja" -> JsonPrimitive(true)
            "nein" -> JsonPrimitive(false)
            else -> JsonNull
        }
        rein.isEmpty() -> JsonNull
        feld in JAHRE -> rein.toIntOrNull()?.takeIf { it in 1000..2100 }?.let(::JsonPrimitive)
        feld == "isbn" -> Isbn.lese(rein)?.let(::JsonPrimitive)
        feld in SPRACHEN -> rein.lowercase().takeIf(Werte.SPRACHE::matches)?.let(::JsonPrimitive)
        else -> {
            val laenge = if (feld == "widmung") Werte.LANGTEXT_MAX else Werte.TEXT_MAX
            bereinigt(rein, laenge)?.let(::JsonPrimitive)
        }
    }
}

/** Der Wert, wenn die Eingabe zum Feld passt und sich etwas geändert hat. */
fun speicherbar(buch: Buch, feld: String, text: String): JsonElement? =
    feldwert(feld, text).takeIf { text.trim() != vorher(buch, feld).trim() }

/** Womit die Korrektur eines Felds beginnt. */
fun vorher(buch: Buch, feld: String): String = buch.vorgaben[feld].orEmpty()

@Composable
fun Korrigieren(modell: AppModell, buch: Buch, beiEnde: () -> Unit, start: String? = null) {
    var feld by remember { mutableStateOf(start) }
    var text by remember { mutableStateOf(start?.let { vorher(buch, it) }.orEmpty()) }
    val gewaehlt = feld
    if (gewaehlt == null) {
        Frage("Was korrigieren?", null, beiEnde, {}) {
            for (f in Werte.FELDER) {
                OutlinedButton(
                    {
                        feld = f
                        text = vorher(buch, f)
                    },
                    Modifier.fillMaxWidth(),
                ) { Text(feldText(f)) }
            }
        }
        return
    }
    val wert = speicherbar(buch, gewaehlt, text)
    Frage(feldText(gewaehlt), "Speichern", beiEnde, {
        wert?.let { modell.gib(Eingabe.AngabeKorrigiert(buch.exemplar, gewaehlt, it)) }
        beiEnde()
    }, jaMoeglich = wert != null) {
        if (gewaehlt == "signiert") {
            Auswahl(
                listOf("ja", "nein", ""), text,
                { mapOf("ja" to "Ja", "nein" to "Nein", "" to "Unbekannt").getValue(it) },
            ) { text = it }
        } else {
            OutlinedTextField(
                text, { text = it }, Modifier.fillMaxWidth(),
                label = { Text(if (gewaehlt in LISTEN) "Je Zeile ein Name" else feldText(gewaehlt)) },
                singleLine = gewaehlt !in LISTEN && gewaehlt != "widmung",
            )
            Hinweis("Leer heißt: Das Buch hat diese Angabe nicht.")
            if (feldwert(gewaehlt, text) == null) {
                Warnung(
                    when (gewaehlt) {
                        "isbn" -> "Das ist keine gültige ISBN."
                        in JAHRE -> "Ein Jahr zwischen 1000 und 2100."
                        else -> "Ein Sprachkürzel wie de, en oder ru."
                    },
                )
            }
        }
    }
}

@Composable
fun Vormerken(modell: AppModell, exemplar: String, beiEnde: () -> Unit) {
    var art by remember { mutableStateOf("unbestimmt") }
    var grund by remember { mutableStateOf("") }
    Frage("Vormerken", "Vormerken", beiEnde, {
        modell.gib(Eingabe.Vorgemerkt(exemplar = exemplar, artDesWerts = art, grund = bereinigt(grund)))
        beiEnde()
    }) {
        Hinweis("Das Buch kommt in keine Verkaufsliste, bis du entschieden hast.")
        Marken(Werte.WERTARTEN, art, ::wertText) { art = it }
        OutlinedTextField(grund, { grund = it }, Modifier.fillMaxWidth(), label = { Text("Grund (freiwillig)") })
    }
}

@Composable
fun Status(modell: AppModell, buch: Buch, zumAufloesen: Boolean, beiEnde: () -> Unit) {
    var status by remember { mutableStateOf(buch.status) }
    val werte = if (zumAufloesen) Werte.STATUS - "vorhanden" else listOf("vorhanden", "abgegeben")
    val gesperrt = gesperrteStatus(buch, zumAufloesen)
    Frage("Status", "Speichern", beiEnde, {
        status?.let { modell.gib(Eingabe.StatusGeaendert(buch.exemplar, it)) }
        beiEnde()
    }, jaMoeglich = status != null && status != buch.status) {
        if (buch.status == "abgegeben") {
            Hinweis("Abgegeben: Zurück geht nur auf „${statusText(anfangsstatus(zumAufloesen))}“.")
        } else if (gesperrt.isNotEmpty()) {
            Hinweis("Vorgemerkt: Manches geht erst nach der Entscheidung.")
        }
        Auswahl(werte, status, ::statusText, gesperrt) { status = it }
    }
}

@Composable
fun Paket(modell: AppModell, stand: Stand, buch: Buch, beiEnde: () -> Unit) {
    var paket by remember { mutableStateOf(buch.paket.orEmpty()) }
    val vorhandene = stand.buecher.values.mapNotNull { it.paket }.distinct().sorted()
    val rein = paket.trim()
    fun sende(wert: String?) {
        modell.gib(Eingabe.PaketZugeordnet(buch.exemplar, wert))
        beiEnde()
    }
    if (buch.vorgemerkt) {
        Frage("Paket ${buch.paket}", "Aus dem Paket nehmen", beiEnde, { sende(null) }) {
            Text("Das Buch ist gesperrt und gehört in kein Paket.")
        }
        return
    }
    Frage("Paket", "Zuordnen", beiEnde, { sende(rein) }, jaMoeglich = Werte.CODE.matches(rein)) {
        if (vorhandene.isNotEmpty()) Marken(vorhandene, rein, { it }) { paket = it }
        OutlinedTextField(paket, { paket = it }, label = { Text("Kurzbezeichnung, etwa P1") }, singleLine = true)
        if (buch.paket != null) OutlinedButton({ sende(null) }) { Text("Aus dem Paket nehmen") }
    }
}

/** Alle Arten von Entscheidungen. arten nennt die Gründe, die hier zu sehen sind. */
@Composable
fun Entscheiden(modell: AppModell, stand: Stand, exemplar: String, beiEnde: () -> Unit) {
    val besonderes = stand.besondere.firstOrNull { it.exemplar == exemplar }
    val gruende = besonderes?.gruende.orEmpty()
    val vomServer = gruende.map { it.art_des_werts }.distinct()
    // Eigene Vormerkungen, die der Server noch nicht in seiner Liste hat.
    val eigene = stand.buecher[exemplar]?.gruende.orEmpty() - vomServer.toSet()
    val arten = vomServer + eigene
    // Wer nicht alle Gründe des Servers kennt, kann sie nicht alle abhaken.
    val geladen = besonderes != null
    // Beim Hindernis ersetzt die Freigabe die Prüfung, auch für ein Buch ohne Gründe. Ein gesperrtes
    // braucht weiter seine Gründe: Wer sie nicht gesehen hat, gibt nicht frei.
    val vorschlag = stand.hindernis(exemplar)
    val hindernis = vorschlag != null
    // Entschieden und beim Server ohne Grund: Dann hält nur noch die Entscheidung.
    val nurEntschieden = besonderes == null && stand.buecher[exemplar]?.entscheidung != null
    val ohneGruende = stand.besondereDa &&
        (nurEntschieden || vorschlag != null && stand.buecher[exemplar]?.vorgemerkt != true)
    val freigebbar = geladen || ohneGruende
    // Kommt bei offenem Dialog ein Grund dazu, will er gesehen sein: neu wählen.
    var entscheidung by remember(arten, freigebbar) { mutableStateOf<String?>(null) }
    var notiz by remember { mutableStateOf("") }
    Frage("Entscheiden", "Speichern", beiEnde, {
        entscheidung?.let {
            modell.gib(Eingabe.EntscheidungBesonders(exemplar, it, arten, bereinigt(notiz, Werte.LANGTEXT_MAX)))
        }
        beiEnde()
    }, jaMoeglich = entscheidung != null) {
        for (g in gruende) {
            Text("${wertText(g.art_des_werts)}: ${g.grund ?: "ohne Angabe"}")
            g.beleg?.let { Hinweis("Beleg: $it") }
        }
        for (art in eigene) Text("${wertText(art)}: eigene Vormerkung")
        if (!freigebbar) Hinweis("Die Gründe sind noch nicht geladen; „Doch verkaufen“ geht erst danach.")
        if (freigebbar && hindernis) Hinweis("„Doch verkaufen“ gilt, bis sich am Buch etwas ändert, etwa durch ein neues Foto.")
        Auswahl(
            Werte.ENTSCHEIDUNGEN, entscheidung, ::entscheidungText,
            if (freigebbar) emptySet() else setOf("doch_verkaufen"),
        ) { entscheidung = it }
        OutlinedTextField(notiz, { notiz = it }, Modifier.fillMaxWidth(), label = { Text("Notiz (freiwillig)") })
    }
}
