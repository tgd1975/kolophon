package io.github.tgd1975.kolophon.erfassung.ui

import io.github.tgd1975.kolophon.erfassung.daten.ZEITFOLGE
import io.github.tgd1975.kolophon.api.BesonderesBuch
import io.github.tgd1975.kolophon.api.Besondere
import io.github.tgd1975.kolophon.api.Info
import io.github.tgd1975.kolophon.api.IsbnListe
import io.github.tgd1975.kolophon.api.IsbnListen
import io.github.tgd1975.kolophon.api.VerkaufsVorschlaege
import io.github.tgd1975.kolophon.api.VerkaufsVorschlag
import io.github.tgd1975.kolophon.api.VertragJson
import io.github.tgd1975.kolophon.erfassung.abgleich.Ablage
import io.github.tgd1975.kolophon.erfassung.daten.AblageZeile
import io.github.tgd1975.kolophon.erfassung.daten.AufnahmeZeile
import io.github.tgd1975.kolophon.erfassung.daten.BildZeile
import io.github.tgd1975.kolophon.erfassung.daten.Datenbank
import io.github.tgd1975.kolophon.erfassung.daten.EintragZeile
import io.github.tgd1975.kolophon.erfassung.daten.EreignisZeile
import io.github.tgd1975.kolophon.erfassung.daten.Zustand
import io.github.tgd1975.kolophon.erfassung.daten.zusammengesetzt
import io.github.tgd1975.kolophon.erfassung.fach.Buch
import io.github.tgd1975.kolophon.erfassung.fach.OffenesRohbild
import io.github.tgd1975.kolophon.erfassung.fach.Paketinhalt
import io.github.tgd1975.kolophon.erfassung.fach.bodenstand
import io.github.tgd1975.kolophon.erfassung.fach.pakete
import io.github.tgd1975.kolophon.erfassung.fach.Posteingang
import io.github.tgd1975.kolophon.erfassung.fach.Sicht
import kotlinx.coroutines.flow.Flow
import kotlinx.coroutines.flow.combine
import kotlinx.serialization.DeserializationStrategy

/** Alles, was die Oberfläche zeigt, aus der Datenbank der aktiven Sammlung. */
data class Stand(
    val aufnahmen: List<AufnahmeZeile> = emptyList(),
    val bilder: List<BildZeile> = emptyList(),
    val ereignisse: List<EreignisZeile> = emptyList(),
    val buecher: Map<String, Buch> = emptyMap(),
    val posteingang: Posteingang = Posteingang(),
    val neu: Int = 0,
    val info: Info? = null,
    val listen: List<IsbnListe> = emptyList(),
    val besondere: List<BesonderesBuch> = emptyList(),
    /** Die Liste der besonderen Bücher liegt vor; ein Buch, das fehlt, hat dann keine Gründe. */
    val besondereDa: Boolean = false,
    val vorschlaege: List<VerkaufsVorschlag> = emptyList(),
    val pakete: List<Paketinhalt> = emptyList(),
    /** Fotos, in denen etwas vorgemerkt ist. */
    val markiert: Set<String> = emptySet(),
    /** Bücher, die wegen eines eigenen Nachfotos gerade in keiner Liste und keinem Paket stehen. */
    val nachfotoUnterwegs: Set<String> = emptySet(),
    /** Je Aufnahme das Bild, das der Server nicht nimmt. */
    val abgelehnteBilder: Map<String, String> = emptyMap(),
    val vorschlaegeGekuerzt: Boolean = false,
    /** Bilder, mit denen ein Boden beginnt, je mit ihrer Aufnahme. */
    val bodenwechsel: Map<String, String> = emptyMap(),
    /** Aufnahmen, deren nächstes Foto einen Boden beginnt. */
    val bodenWartet: Set<String> = emptySet(),
    /** Was vom Server kam, sich aber nicht lesen lässt. */
    val unlesbar: Int = 0,
    /** Bilder der Kamera, die noch nicht eingetragen sind. */
    val rohbilder: List<OffenesRohbild> = emptyList(),
    val erreicht: Long? = null,
    val uhrAbweichung: Long? = null,
) {
    /** Fotos, die auf einen Menschen warten, weil sie sich nicht eintragen lassen. */
    val unlesbareRohbilder get() = rohbilder.filter { !it.lesbar }

    /** Noch nicht eingetragene Fotos dieser Aufnahme. */
    fun wartendeRohbilder(aufnahme: String?) =
        if (aufnahme == null) emptyList() else rohbilder.filter { it.auftrag?.aufnahme == aufnahme }

    fun bilderVon(aufnahme: String) = bilder.filter { it.aufnahme == aufnahme }

    fun bodenstand(aufnahme: String) = bodenstand(
        bilderVon(aufnahme).map { it.id }, bodenwechsel.filterValues { it == aufnahme }.keys, aufnahme in bodenWartet,
    )

    /** Die zuletzt begonnene eingetragene offene Aufnahme dieser Art. */
    fun offene(art: String) = aufnahmen.filter { it.art == art && it.abgeschlossen == null }
        .sortedWith(compareBy(ZEITFOLGE) { it.begonnen }).lastOrNull()

    val wartendeAufnahmen get() = aufnahmen.filter { it.abgeschlossen != null && !it.fertig }
    /** Aufnahmen, die ohne den Menschen nicht weiterkommen. */
    val festhaengende get() = wartendeAufnahmen.filter { it.endgueltig }
    val wartendeEingaben get() = ereignisse.filter { it.zustand == Zustand.WARTET }
    val abgelehnte get() = ereignisse.filter { it.zustand == Zustand.ABGELEHNT }
}

private fun <T> lies(werte: Map<String, String>, name: String, leser: DeserializationStrategy<T>): T? =
    zusammengesetzt(werte, name)?.let { runCatching { VertragJson.decodeFromString(leser, it) }.getOrNull() }

private fun baue(
    aufnahmen: List<AufnahmeZeile>,
    bilder: List<BildZeile>,
    ereignisse: List<EreignisZeile>,
    eintraege: List<EintragZeile>,
    ablage: List<AblageZeile>,
): Stand {
    val werte = ablage.associate { it.name to it.inhalt }
    val listen = lies(werte, Ablage.LISTEN, IsbnListen.serializer())
    val vorschlaege = lies(werte, Ablage.VORSCHLAEGE, VerkaufsVorschlaege.serializer())
    val besondere = lies(werte, Ablage.BESONDERE, Besondere.serializer())
    val buecher = Sicht.buecher(eintraege, ereignisse, bilder, besondere?.buecher.orEmpty(), aufnahmen)
    val markiert = werte.keys.filter { it.startsWith(Ablage.MARKIERT) }.map { it.removePrefix(Ablage.MARKIERT) }.toSet()
    val nachfotoUnterwegs = Sicht.mitNachfotoUnterwegs(aufnahmen, bilder, eintraege, markiert)
    // Was wegen eigener Eingaben oder Nachfotos gerade fehlt, für Listen, Vorschläge und Pakete.
    val ohne = Sicht.nichtImVerkauf(ereignisse, bilder, buecher, aufnahmen, eintraege) + nachfotoUnterwegs
    // Antworten, die da sind, sich aber nicht lesen lassen, zählen wie einzelne Einträge.
    val verloren = listOf(
        Ablage.LISTEN to listen, Ablage.VORSCHLAEGE to vorschlaege, Ablage.BESONDERE to besondere,
    ).count { (name, gelesen) -> gelesen == null && name in werte }
    return Stand(
        aufnahmen = aufnahmen,
        bilder = bilder,
        ereignisse = ereignisse,
        buecher = buecher,
        posteingang = Posteingang.aus(eintraege, buecher, ereignisse),
        neu = eintraege.count { it.neu },
        info = lies(werte, Ablage.INFO, Info.serializer()),
        listen = Sicht.listen(listen?.listen.orEmpty(), ohne + Sicht.nichtInListen(ereignisse), buecher),
        unlesbar = Sicht.unlesbare(eintraege) + verloren,
        besondere = Sicht.besondere(besondere?.buecher.orEmpty().distinctBy { it.exemplar }, ereignisse),
        besondereDa = besondere != null,
        vorschlaege = vorschlaege?.eintraege.orEmpty().distinctBy { it.exemplar }.filter { it.exemplar !in ohne },
        abgelehnteBilder = aufnahmen.filter { it.endgueltig }
            .mapNotNull { a -> werte[Ablage.ABGELEHNTES_BILD + a.id]?.let { a.id to it } }.toMap(),
        vorschlaegeGekuerzt = vorschlaege?.weiter != null,
        bodenwechsel = werte.filterKeys { it.startsWith(Ablage.BODEN) }.mapKeys { it.key.removePrefix(Ablage.BODEN) },
        bodenWartet = werte.keys.filter { it.startsWith(Ablage.BODEN_WARTET) }
            .map { it.removePrefix(Ablage.BODEN_WARTET) }.toSet(),
        pakete = pakete(buecher, ohne),
        markiert = markiert,
        nachfotoUnterwegs = nachfotoUnterwegs,
        erreicht = werte[Ablage.ERREICHT]?.toLongOrNull(),
        uhrAbweichung = werte[Ablage.UHR_ABWEICHUNG]?.toLongOrNull(),
    )
}

fun beobachte(db: Datenbank): Flow<Stand> {
    val z = db.zugriff()
    return combine(
        z.beobachteAufnahmen(), z.beobachteBilder(), z.beobachteEreignisse(), z.beobachteEintraege(),
        z.beobachteAblage(), ::baue,
    )
}
