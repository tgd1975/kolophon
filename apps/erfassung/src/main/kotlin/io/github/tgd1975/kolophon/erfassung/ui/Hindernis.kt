package io.github.tgd1975.kolophon.erfassung.ui

import androidx.compose.material3.Button
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import io.github.tgd1975.kolophon.api.VerkaufsVorschlag
import io.github.tgd1975.kolophon.api.Werte
import io.github.tgd1975.kolophon.erfassung.daten.EreignisZeile
import io.github.tgd1975.kolophon.erfassung.daten.Zustand
import io.github.tgd1975.kolophon.erfassung.fach.Buch
import io.github.tgd1975.kolophon.erfassung.fach.Sicht

/** Stände, bei denen noch niemand anders entschieden hat; ein ungeprüftes Buch ist „offen“. */
private val IM_VERKAUF = setOf("offen", "verkaufen")

/**
 * Die Hindernisse, bei denen die App die Freigabe von sich aus anbietet. Nur genau die Texte des
 * Vertrags sind eines; jeder andere `hinweis` wird bloß angezeigt. Zurückgehaltene Bücher laufen
 * über ihre Gründe bei den besonderen.
 */
fun Stand.hindernisse(): List<VerkaufsVorschlag> = vorschlaege.filter {
    it.hinweis in Werte.HINDERNISSE && it.status in IM_VERKAUF && !it.zurueckgehalten
}

fun Stand.hindernis(exemplar: String): VerkaufsVorschlag? = hindernisse().firstOrNull { it.exemplar == exemplar }

fun Stand.offeneFreigabe(exemplar: String): EreignisZeile? {
    // Nur eine gescannte ISBN ist ein voriger Scan; was der Katalog nannte, zählt nicht.
    val gescannt = vorschlaege.firstOrNull { it.exemplar == exemplar }?.takeIf { it.isbn_aus_scan }?.isbn
    return Sicht.offeneFreigabe(ereignisse, aufnahmen, exemplar, gescannt)
}

@Composable
fun FreigabeUnterwegs(freigabe: EreignisZeile) = Hinweis(
    if (freigabe.zustand == Zustand.WARTET) {
        "Freigabe wartet auf den Versand."
    } else {
        "Freigabe gesendet. Die Liste zeigt sie erst nach dem nächsten Lauf."
    },
)

/** Das Buch zum Korrigieren, auch wenn dazu noch keine Rückmeldung am Handy liegt. */
fun Stand.zumKorrigieren(exemplar: String): Buch? =
    buecher[exemplar] ?: hindernis(exemplar)?.let { Buch(exemplar, null, it.standort, "unlesbar") }

/**
 * Was beim Hindernis zu tun ist. Eine Freigabe unterwegs wird nicht noch einmal angeboten; was der
 * Server danach meldet, zählt, und eine alte Entscheidung versteckt es nicht.
 */
@Composable
fun HindernisInhalt(
    stand: Stand,
    vorschlag: VerkaufsVorschlag,
    /** null: Die Seite hat dafür schon einen Knopf. */
    beiEntscheiden: (() -> Unit)?,
    beiTitel: () -> Unit,
) {
    val titelFehlt = vorschlag.hinweis == Werte.TITEL_EINTRAGEN
    Warnung(vorschlag.hinweis.orEmpty())
    Text(
        if (titelFehlt) {
            "Ohne Titel lässt sich nicht prüfen, ob das Buch besonders ist."
        } else {
            "Die Prüfung auf besondere Bücher ist hier nicht gelungen."
        },
    )
    Sicht.offenerTitel(stand.ereignisse, vorschlag.exemplar)?.let {
        Hinweis("Titel „$it“ ist noch nicht verarbeitet.")
    }
    val freigabe = stand.offeneFreigabe(vorschlag.exemplar)
    freigabe?.let { FreigabeUnterwegs(it) }
    Reihe {
        if (titelFehlt) Button(beiTitel) { Text("Titel eingeben") }
        if (beiEntscheiden != null && freigabe == null) {
            if (titelFehlt) {
                OutlinedButton(beiEntscheiden) { Text("Entscheiden") }
            } else {
                Button(beiEntscheiden) { Text("Entscheiden") }
            }
        }
    }
}
