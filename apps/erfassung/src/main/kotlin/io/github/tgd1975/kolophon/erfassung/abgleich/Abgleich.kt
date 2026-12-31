package io.github.tgd1975.kolophon.erfassung.abgleich

import io.github.tgd1975.kolophon.api.Antwort
import io.github.tgd1975.kolophon.api.ApiKlient
import io.github.tgd1975.kolophon.api.AufnahmeAbschluss
import io.github.tgd1975.kolophon.api.AufnahmeAnlegen
import io.github.tgd1975.kolophon.api.Besondere
import io.github.tgd1975.kolophon.api.BildAngabe
import io.github.tgd1975.kolophon.api.Ereignis
import io.github.tgd1975.kolophon.api.Info
import io.github.tgd1975.kolophon.api.IsbnListen
import io.github.tgd1975.kolophon.api.Standort
import io.github.tgd1975.kolophon.api.VerkaufsVorschlaege
import io.github.tgd1975.kolophon.api.VerkaufsVorschlag
import io.github.tgd1975.kolophon.api.VertragJson
import io.github.tgd1975.kolophon.api.Werte
import io.github.tgd1975.kolophon.api.Zeit
import io.github.tgd1975.kolophon.erfassung.daten.AblageZeile
import io.github.tgd1975.kolophon.erfassung.daten.AufnahmeZeile
import io.github.tgd1975.kolophon.erfassung.daten.Dateien
import io.github.tgd1975.kolophon.erfassung.daten.Datenbank
import io.github.tgd1975.kolophon.erfassung.daten.EintragZeile
import io.github.tgd1975.kolophon.erfassung.daten.EreignisZeile
import io.github.tgd1975.kolophon.erfassung.daten.Quelle
import io.github.tgd1975.kolophon.erfassung.daten.Zeitstempel
import io.github.tgd1975.kolophon.erfassung.daten.Zustand
import io.github.tgd1975.kolophon.erfassung.daten.liesLang
import io.github.tgd1975.kolophon.erfassung.daten.schreibeLang
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonObject
import java.io.File

enum class Ergebnis {
    /** Alles gesendet, was jetzt geht. */
    FERTIG,

    /** Vorübergehend gestört, gleich noch einmal. */
    SPAETER,

    /** Ohne den Menschen geht es nicht weiter. */
    ANGEHALTEN,
}

data class Lauf(val ergebnis: Ergebnis, val ursache: String? = null)

/** Namen der Werte in der Tabelle ablage. */
object Ablage {
    const val INFO = "info"
    const val LISTEN = "listen"
    const val VORSCHLAEGE = "vorschlaege"
    const val BESONDERE = "besondere"

    /** Wanduhr des letzten Laufs, der den Server erreicht hat. */
    const val ERREICHT = "erreicht"

    /** Abweichung der Uhr des Handys, solange sie falsch geht. */
    const val UHR_ABWEICHUNG = "uhr_abweichung"

    /** Davor steht je ein Foto, in dem etwas vorgemerkt ist; bleibt auch nach dem Versand. */
    const val MARKIERT = "markiert/"
    internal const val DATENBESTAND = "datenbestand"
    internal const val SEIT_RUECKMELDUNG = "seit_rueckmeldung"
    internal const val SEIT_AENDERUNG = "seit_aenderung"
    internal const val UHRFEHLER = "uhrfehler"
}

private const val ZEIT_FALSCH = "zeit_falsch"

/** Ein Lauf: Eingaben und Aufnahmen senden, Rückmeldungen holen. Jeder Schritt ist wiederholbar. */
class Abgleich(
    private val db: Datenbank,
    private val dateien: Dateien,
    private val klient: ApiKlient,
    private val uhr: Uhr,
    private val sammlung: String,
) {
    private val z = db.zugriff()

    private class Abbruch(val lauf: Lauf) : Exception()

    suspend fun laufe(): Lauf = withContext(Dispatchers.IO) {
        try {
            durchlauf()
        } catch (e: Abbruch) {
            e.lauf
        } catch (e: CancellationException) {
            throw e
        } catch (e: Exception) {
            // Nie abstürzen: Was der Server schickt, darf die App höchstens aufhalten. Die
            // Meldung der Ausnahme bleibt weg, sie könnte Inhalte enthalten.
            Lauf(Ergebnis.SPAETER, "unerwartet")
        }
    }

    private suspend fun durchlauf(): Lauf {
        val antwort = klient.info()
        val info = wert(antwort)
        val serverZeit = (antwort as Antwort.Erfolg).serverZeit
        if (info.sammlung.kennung != sammlung) return Lauf(Ergebnis.ANGEHALTEN, "sammlung_falsch")
        uebernimm(info, serverZeit)

        serverZeit?.let { berichtigeUhr(it) }
        var zeitFalsch = sende(info)
        if (zeitFalsch && serverZeit != null) {
            if (Uhrkorrektur.istRichtig(uhr.jetzt(), serverZeit)) {
                // Die Uhr ist schon wieder richtig: berichtigen und gleich noch einmal senden.
                berichtigeUhr(serverZeit)
                zeitFalsch = sende(info)
            } else {
                merkeUhrfehler(serverZeit)
            }
        }

        holeRueckmeldungen(info.letzte_rueckmeldung)
        holeAenderungen(info.letzte_aenderung)
        if ("verkauf" in info.faehigkeiten && info.sammlung.zumAufloesen) holeVerkauf()
        vergissVerarbeitete(info)
        if ("images" in info.faehigkeiten) holeBilder()
        return Lauf(Ergebnis.FERTIG, if (zeitFalsch) ZEIT_FALSCH else null)
    }

    /** Vorübergehendes und Sperrendes beenden den Lauf, damit die Reihenfolge erhalten bleibt. */
    private fun stoerung(antwort: Antwort<*>): Lauf? = when (antwort) {
        is Antwort.Erfolg -> null
        Antwort.KeinNetz -> Lauf(Ergebnis.SPAETER, "kein_netz")
        is Antwort.Abgelehnt -> when {
            antwort.status == 401 -> Lauf(Ergebnis.ANGEHALTEN, "nicht_angemeldet")
            antwort.code == "geraet_falsch" -> Lauf(Ergebnis.ANGEHALTEN, "geraet_falsch")
            antwort.status == 429 || antwort.status >= 500 -> Lauf(Ergebnis.SPAETER, antwort.code ?: "intern")
            // Ohne Körper nach Vertrag antwortet etwas anderes, etwa ein falscher Basispfad.
            antwort.code == null -> Lauf(Ergebnis.SPAETER, "antwort_unlesbar")
            else -> null
        }
    }

    /** Der Wert einer Antwort, ohne die es nicht weitergeht. */
    private fun <T> wert(antwort: Antwort<T>): T = when (antwort) {
        is Antwort.Erfolg -> antwort.wert
        else -> throw Abbruch(
            stoerung(antwort) ?: Lauf(Ergebnis.ANGEHALTEN, (antwort as Antwort.Abgelehnt).code),
        )
    }

    private suspend fun uebernimm(info: Info, serverZeit: Long?) {
        val bisher = z.lies(Ablage.DATENBESTAND)
        if (bisher != null && bisher != info.datenbestand) {
            leere(Quelle.RUECKMELDUNG, Ablage.SEIT_RUECKMELDUNG)
            leere(Quelle.AENDERUNG, Ablage.SEIT_AENDERUNG)
            listOf(Ablage.LISTEN, Ablage.VORSCHLAEGE, Ablage.BESONDERE).forEach { z.entferneMitTeilen(it) }
        }
        schreibe(Ablage.DATENBESTAND, info.datenbestand)
        schreibe(Ablage.INFO, VertragJson.encodeToString(Info.serializer(), info))
        schreibe(Ablage.ERREICHT, uhr.jetzt().wand.toString())
        val abweichung = serverZeit?.let { uhr.jetzt().wand - it }
        if (abweichung != null && kotlin.math.abs(abweichung) > Uhrkorrektur.SPIELRAUM) {
            schreibe(Ablage.UHR_ABWEICHUNG, abweichung.toString())
        } else {
            z.entferne(Ablage.UHR_ABWEICHUNG)
        }
    }

    private suspend fun schreibe(name: String, inhalt: String) = z.schreibe(AblageZeile(name, inhalt))

    private suspend fun leere(quelle: String, zeiger: String) {
        z.loescheEintraege(quelle)
        z.entferne(zeiger)
    }

    /** true, wenn etwas wegen der Uhr abgelehnt wurde. */
    private suspend fun sende(info: Info): Boolean {
        // Eingaben zuerst: Sie sind klein, und eine Vormerkung soll bald sperren.
        val ereignisse = sendeEreignisse(info)
        var aufnahmen = false
        for (aufnahme in z.aufnahmen()) {
            if (aufnahme.abgeschlossen == null || aufnahme.fertig || aufnahme.endgueltig) continue
            aufnahmen = sendeAufnahme(aufnahme, zweiterVersuch = false) || aufnahmen
        }
        return ereignisse || aufnahmen
    }

    private fun EreignisZeile.alsEreignis() = Ereignis(
        kennung, geraet, Zeit.text(zeit.wand), sammlung, art, Json.parseToJsonElement(daten) as JsonObject,
    )

    private suspend fun sendeEreignisse(info: Info): Boolean {
        var rest = z.ereignisse().filter { it.zustand == Zustand.WARTET && it.sammlung == sammlung }
        var hoechstens = EREIGNISSE_JE_STAPEL
        var zeitFalsch = false
        while (rest.isNotEmpty()) {
            val stapel = packe(rest, hoechstens, info.grenzen.json_bytes)
            val antwort = klient.ereignisse(stapel.map { it.alsEreignis() })
            if (antwort is Antwort.Abgelehnt && antwort.status == 413 && stapel.size > 1) {
                hoechstens = stapel.size / 2
                continue
            }
            val ergebnisse = wert(antwort).ergebnisse
            val serverZeit = (antwort as Antwort.Erfolg).serverZeit ?: uhr.jetzt().wand
            for (ergebnis in ergebnisse) {
                val zeile = stapel.getOrNull(ergebnis.stelle) ?: continue
                val neu = when {
                    ergebnis.ergebnis == "angenommen" || ergebnis.ergebnis == "bekannt" -> zeile.copy(
                        zustand = Zustand.GESENDET, grund = null, meldung = null, angenommenAm = serverZeit,
                    )
                    ergebnis.ergebnis != "abgelehnt" -> zeile
                    ergebnis.grund in Werte.GRUENDE_ENDGUELTIG ->
                        zeile.copy(zustand = Zustand.ABGELEHNT, grund = ergebnis.grund, meldung = ergebnis.meldung)
                    else -> zeile.copy(grund = ergebnis.grund, meldung = ergebnis.meldung)
                }
                if (ergebnis.grund == ZEIT_FALSCH) zeitFalsch = true
                z.aendere(neu)
            }
            rest = rest.drop(stapel.size)
        }
        return zeitFalsch
    }

    /** So viele Ereignisse, wie in einen Körper passen, mindestens eines. */
    private fun packe(rest: List<EreignisZeile>, hoechstens: Int, bytes: Long): List<EreignisZeile> {
        var groesse = ApiKlient.stapel(emptyList()).length.toLong()
        var n = 0
        while (n < rest.size && n < hoechstens) {
            groesse += VertragJson.encodeToString(Ereignis.serializer(), rest[n].alsEreignis()).toByteArray().size + 1
            if (n > 0 && groesse > bytes) break
            n++
        }
        return rest.take(n)
    }

    private suspend fun endgueltig(aufnahme: AufnahmeZeile, grund: String?): Boolean {
        z.aendere(aufnahme.copy(endgueltig = true, grund = grund ?: "antwort_unlesbar"))
        return false
    }

    private suspend fun wegenUhr(aufnahme: AufnahmeZeile): Boolean {
        z.aendere(aufnahme.copy(grund = ZEIT_FALSCH))
        return true
    }

    /** Der Server kennt die Aufnahme nicht mehr: alles von vorn, beim zweiten Mal erst später. */
    private suspend fun vonVorn(aufnahme: AufnahmeZeile, zweiterVersuch: Boolean): Boolean {
        val neu = aufnahme.copy(angelegt = false)
        z.aendere(neu)
        z.bilder(aufnahme.id).forEach { z.aendere(it.copy(hochgeladen = false)) }
        if (zweiterVersuch) throw Abbruch(Lauf(Ergebnis.SPAETER, "nicht_gefunden"))
        return sendeAufnahme(neu, zweiterVersuch = true)
    }

    private suspend fun sendeAufnahme(zeile: AufnahmeZeile, zweiterVersuch: Boolean): Boolean {
        var aufnahme = zeile
        if (!aufnahme.angelegt) {
            val antwort = klient.aufnahmeAnlegen(
                AufnahmeAnlegen(
                    aufnahme.id, sammlung, aufnahme.geraet, aufnahme.art,
                    VertragJson.decodeFromString(Standort.serializer(), aufnahme.standort),
                    Zeit.text(aufnahme.begonnen.wand), aufnahme.exemplar,
                ),
            )
            val gespeichert = when (antwort) {
                is Antwort.Erfolg -> antwort.wert.bilder
                else -> {
                    stoerung(antwort)?.let { throw Abbruch(it) }
                    val abgelehnt = antwort as Antwort.Abgelehnt
                    when {
                        abgelehnt.code == ZEIT_FALSCH -> return wegenUhr(aufnahme)
                        abgelehnt.status == 404 -> {
                            z.aendere(aufnahme.copy(grund = "sammlung_falsch"))
                            throw Abbruch(Lauf(Ergebnis.ANGEHALTEN, "sammlung_falsch"))
                        }
                        abgelehnt.status == 409 -> {
                            // Schon da, etwa weil die erste Antwort verloren ging: dort weitermachen.
                            val stand = wert(klient.aufnahmeStand(aufnahme.id))
                            if (stand.art != aufnahme.art) return endgueltig(aufnahme, abgelehnt.code)
                            stand.bilder
                        }
                        else -> return endgueltig(aufnahme, abgelehnt.code)
                    }
                }
            }
            aufnahme = aufnahme.copy(angelegt = true, grund = null)
            z.aendere(aufnahme)
            z.bilder(aufnahme.id).filter { it.id in gespeichert }.forEach { z.aendere(it.copy(hochgeladen = true)) }
        }

        for (bild in z.bilder(aufnahme.id)) {
            if (bild.hochgeladen) continue
            val datei = bild.datei?.let(::File)?.takeIf { it.exists() } ?: return endgueltig(aufnahme, "datei_fehlt")
            val antwort = klient.bildHochladen(aufnahme.id, bild.id, datei, bild.sha256)
            val falsch = when (antwort) {
                is Antwort.Erfolg -> antwort.wert.sha256 != bild.sha256
                else -> {
                    stoerung(antwort)?.let { throw Abbruch(it) }
                    val abgelehnt = antwort as Antwort.Abgelehnt
                    if (abgelehnt.status == 404) return vonVorn(aufnahme, zweiterVersuch)
                    if (abgelehnt.code != "pruefsumme_falsch") return endgueltig(aufnahme, abgelehnt.code)
                    true
                }
            }
            if (falsch) {
                // Kann bei der Übertragung passiert sein: ein paar Mal wiederholen.
                val versuche = aufnahme.versuche + 1
                aufnahme = aufnahme.copy(versuche = versuche, grund = "pruefsumme_falsch")
                z.aendere(aufnahme)
                if (versuche >= VERSUCHE) return endgueltig(aufnahme, "pruefsumme_falsch")
                throw Abbruch(Lauf(Ergebnis.SPAETER, "pruefsumme_falsch"))
            }
            z.aendere(bild.copy(hochgeladen = true))
        }

        return schliesseAb(aufnahme, zweiterVersuch)
    }

    private suspend fun schliesseAb(aufnahme: AufnahmeZeile, zweiterVersuch: Boolean): Boolean {
        val bilder = z.bilder(aufnahme.id)
        val antwort = klient.aufnahmeAbschliessen(
            aufnahme.id,
            AufnahmeAbschluss(
                bilder.size,
                bilder.map { BildAngabe(it.id, it.sha256, Zeit.text(it.aufgenommen.wand), it.seite, it.barcode) },
                Zeit.text(requireNotNull(aufnahme.abgeschlossen).wand),
            ),
        )
        if (antwort is Antwort.Erfolg && antwort.wert.stand == "abgeschlossen") {
            // Erst jetzt ist alles bestätigt: Die Originale dürfen weg, die Vorschauen bleiben.
            z.aendere(aufnahme.copy(fertig = true, grund = null))
            for (bild in bilder) {
                z.aendere(bild.copy(datei = null, hochgeladen = true))
                bild.datei?.let { File(it).delete() }
            }
            return false
        }
        if (antwort is Antwort.Erfolg) throw Abbruch(Lauf(Ergebnis.SPAETER, "antwort_unlesbar"))
        stoerung(antwort)?.let { throw Abbruch(it) }
        val abgelehnt = antwort as Antwort.Abgelehnt
        return when {
            abgelehnt.code == ZEIT_FALSCH -> wegenUhr(aufnahme)
            abgelehnt.status == 404 -> vonVorn(aufnahme, zweiterVersuch)
            abgelehnt.code == "unvollstaendig" -> {
                val fehlende = abgelehnt.details?.fehlende.orEmpty().toSet()
                bilder.filter { fehlende.isEmpty() || it.id in fehlende }
                    .forEach { z.aendere(it.copy(hochgeladen = false)) }
                if (zweiterVersuch) throw Abbruch(Lauf(Ergebnis.SPAETER, "unvollstaendig"))
                sendeAufnahme(aufnahme, zweiterVersuch = true)
            }
            else -> endgueltig(aufnahme, abgelehnt.code)
        }
    }

    private suspend fun merkeUhrfehler(serverZeit: Long) {
        val jetzt = uhr.jetzt()
        if (jetzt.wand - serverZeit <= Uhrkorrektur.RICHTIG) return
        schreibe(Ablage.UHRFEHLER, "${jetzt.wand - serverZeit};${jetzt.basis};${jetzt.start}")
        fun betroffen(zeit: Zeitstempel) = Uhrkorrektur.betroffen(zeit, jetzt, serverZeit)
        for (e in z.ereignisse().filter { it.zustand == Zustand.WARTET && it.abweichung == null }) {
            betroffen(e.zeit)?.let { z.aendere(e.copy(abweichung = it)) }
        }
        for (a in z.aufnahmen().filter { !it.fertig && it.abweichung == null }) {
            val zeiten = listOfNotNull(a.begonnen, a.abgeschlossen) + z.bilder(a.id).map { it.aufgenommen }
            zeiten.firstNotNullOfOrNull(::betroffen)?.let { z.aendere(a.copy(abweichung = it)) }
        }
    }

    private suspend fun uhrfehler(): Uhrfehler? = z.lies(Ablage.UHRFEHLER)?.split(';')?.let {
        Uhrfehler(it[0].toLong(), it[1].toLong(), it[2].toInt())
    }

    /** Nach dem Richtigstellen: allen noch nicht gespeicherten Zeitpunkten die Abweichung abziehen. */
    private suspend fun berichtigeUhr(serverZeit: Long) {
        val jetzt = uhr.jetzt()
        if (!Uhrkorrektur.istRichtig(jetzt, serverZeit)) return
        val fehler = uhrfehler()
        val ereignisse = z.ereignisse().filter { it.zustand == Zustand.WARTET }
        val aufnahmen = z.aufnahmen().filter { !it.fertig }
        val anlass = fehler != null || ereignisse.any { it.grund == ZEIT_FALSCH || it.abweichung != null } ||
            aufnahmen.any { it.grund == ZEIT_FALSCH || it.abweichung != null }
        if (!anlass) return

        fun neu(zeit: Zeitstempel, abweichung: Long?) =
            Zeitstempel(Uhrkorrektur.berichtige(zeit, abweichung, jetzt, fehler), jetzt.basis, jetzt.start)
        for (e in ereignisse) {
            val grund = e.grund.takeIf { it != ZEIT_FALSCH }
            z.aendere(e.copy(zeit = neu(e.zeit, e.abweichung), abweichung = null, grund = grund))
        }
        for (a in aufnahmen) {
            z.aendere(
                a.copy(
                    // Was der Server schon gespeichert hat, bleibt.
                    begonnen = if (a.angelegt) a.begonnen else neu(a.begonnen, a.abweichung),
                    abgeschlossen = a.abgeschlossen?.let { neu(it, a.abweichung) },
                    abweichung = null,
                    grund = a.grund.takeIf { it != ZEIT_FALSCH },
                ),
            )
            z.bilder(a.id).forEach { z.aendere(it.copy(aufgenommen = neu(it.aufgenommen, a.abweichung))) }
        }
        z.entferne(Ablage.UHRFEHLER)
    }

    private suspend fun holeRueckmeldungen(letzte: Long) =
        hole(Quelle.RUECKMELDUNG, Ablage.SEIT_RUECKMELDUNG, letzte) { seit ->
            val seite = wert(klient.rueckmeldungen(seit))
            for (e in seite.eintraege) {
                uebernimm(Quelle.RUECKMELDUNG, e.art, e.kennung, e.nummer, e.zeitpunkt, e.daten.takeIf { !e.geloescht })
            }
            seite.naechste to seite.weitere
        }

    private suspend fun holeAenderungen(letzte: Long) =
        hole(Quelle.AENDERUNG, Ablage.SEIT_AENDERUNG, letzte) { seit ->
            val seite = wert(klient.aenderungen(seit))
            for (e in seite.eintraege) {
                uebernimm(Quelle.AENDERUNG, e.art, e.kennung, e.nummer, e.zeitpunkt, e.daten.takeIf { !e.geloescht })
            }
            seite.naechste to seite.weitere
        }

    private suspend fun uebernimm(
        quelle: String,
        art: String,
        kennung: String,
        nummer: Long,
        zeitpunkt: String,
        daten: JsonObject?,
    ) {
        if (daten == null) {
            z.loescheEintrag(quelle, art, kennung)
        } else {
            val neu = quelle == Quelle.RUECKMELDUNG
            z.setze(EintragZeile(quelle, art, kennung, nummer, zeitpunkt, daten.toString(), neu))
        }
    }

    private suspend fun hole(
        quelle: String,
        zeiger: String,
        letzte: Long,
        seite: suspend (Long) -> Pair<Long, Boolean>,
    ) {
        var seit = z.lies(zeiger)?.toLong() ?: 0
        if (letzte < seit) {
            leere(quelle, zeiger)
            seit = 0
        }
        while (letzte > seit) {
            val (naechste, weitere) = seite(seit)
            if (naechste <= seit) return
            seit = naechste
            schreibe(zeiger, seit.toString())
            if (!weitere) return
        }
    }

    private suspend fun holeVerkauf() {
        val eintraege = mutableListOf<VerkaufsVorschlag>()
        var ab: String? = null
        var stand: String? = null
        do {
            val seite = wert(klient.vorschlaege(ab))
            eintraege += seite.eintraege
            stand = seite.stand
            ab = seite.weiter.takeIf { seite.eintraege.isNotEmpty() }
        } while (ab != null && eintraege.size < VORSCHLAEGE_HOECHSTENS)
        val listen = wert(klient.isbnListen())
        val besondere = wert(klient.besondere())
        db.schreibeLang(
            Ablage.VORSCHLAEGE,
            VertragJson.encodeToString(VerkaufsVorschlaege.serializer(), VerkaufsVorschlaege(stand, eintraege, null)),
        )
        db.schreibeLang(Ablage.LISTEN, VertragJson.encodeToString(IsbnListen.serializer(), listen))
        db.schreibeLang(Ablage.BESONDERE, VertragJson.encodeToString(Besondere.serializer(), besondere))
    }

    /**
     * Die Rückenbilder zu allem, was am Handy liegt, damit auch ohne Netz etwas zu sehen ist.
     * Gelingt eines nicht, fehlt nur dieses Bild; ohne Verbindung wartet der Rest auf den nächsten Lauf.
     */
    private suspend fun holeBilder() {
        val texte = z.eintraege().map { it.daten } +
            listOfNotNull(db.liesLang(Ablage.BESONDERE), db.liesLang(Ablage.VORSCHLAEGE))
        val summen = texte.flatMap { text -> RUECKENBILD.findAll(text).map { it.groupValues[1] } }.toSet()
        for (summe in summen) {
            val datei = dateien.vomServer(summe, "klein")
            if (datei.exists()) continue
            when (val antwort = klient.bild(summe, "klein")) {
                is Antwort.Erfolg -> runCatching { dateien.schreibe(datei, antwort.wert) }
                Antwort.KeinNetz -> return
                is Antwort.Abgelehnt -> if (stoerung(antwort) != null) return
            }
        }
    }

    /**
     * Angenommene Eingaben bleiben sichtbar, bis die Pipeline danach einmal gelaufen ist; dann
     * stehen sie im Stand des Servers.
     */
    private suspend fun vergissVerarbeitete(info: Info) {
        val stand = info.stand?.let { runCatching { Zeit.millis(it) }.getOrNull() } ?: return
        for (e in z.ereignisse()) {
            val angenommen = e.angenommenAm ?: continue
            if (e.zustand == Zustand.GESENDET && stand > angenommen) z.loescheEreignis(e.kennung)
        }
    }

    private companion object {
        const val EREIGNISSE_JE_STAPEL = 500
        const val VERSUCHE = 3
        const val VORSCHLAEGE_HOECHSTENS = 20_000

        /** Das Feld heißt in allen Antworten gleich; die Prüfsumme kann so nur Hex sein. */
        val RUECKENBILD = Regex("\"ruecken_bild\"\\s*:\\s*\"([0-9a-f]{64})\"")
    }
}
