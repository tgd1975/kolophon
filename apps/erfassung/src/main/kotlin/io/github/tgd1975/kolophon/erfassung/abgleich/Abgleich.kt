package io.github.tgd1975.kolophon.erfassung.abgleich

import androidx.room.withTransaction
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
import io.github.tgd1975.kolophon.erfassung.BuildConfig
import io.github.tgd1975.kolophon.erfassung.daten.ABGEWIESEN
import io.github.tgd1975.kolophon.erfassung.daten.AblageZeile
import io.github.tgd1975.kolophon.erfassung.daten.AufnahmeZeile
import io.github.tgd1975.kolophon.erfassung.daten.BildZeile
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
import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.JsonElement
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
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

/** Schwellen aus config/. */
data class Schwellen(
    val pruefsummeVersuche: Int = BuildConfig.PRUEFSUMME_VERSUCHE,
    val vorschlaegeHoechstens: Int = BuildConfig.VORSCHLAEGE_HOECHSTENS,
    val verkaufMinuten: Int = BuildConfig.VERKAUF_MINUTEN,
    val abgewieseneJeLauf: Int = BuildConfig.ABGEWIESENE_JE_LAUF,
    val eintragBytes: Int = BuildConfig.EINTRAG_BYTES_HOECHSTENS,
    val eintragTiefe: Int = BuildConfig.EINTRAG_TIEFE_HOECHSTENS,
)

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

    /** Mit diesem Bild beginnt ein neuer Boden; der Wert ist die Aufnahme. */
    const val BODEN = "boden/"

    /** Das nächste Foto dieser Aufnahme beginnt einen neuen Boden. */
    const val BODEN_WARTET = "boden_wartet/"

    /** Davor steht je eine Aufnahme; der Wert ist das Foto, das der Server nicht nimmt. */
    const val ABGELEHNTES_BILD = "abgelehntes_bild/"

    /** Davor steht je ein Ereignis, dessen Zeit nach einer falschen Uhr berichtigt ist. */
    internal const val BERICHTIGT = "berichtigt/"
    internal const val VERKAUF_MARKE = "verkauf_marke"
    internal const val VERKAUF_GEHOLT = "verkauf_geholt"
    internal const val DATENBESTAND = "datenbestand"
    internal const val SEIT_RUECKMELDUNG = "seit_rueckmeldung"
    internal const val SEIT_AENDERUNG = "seit_aenderung"
    internal const val UHRFEHLER = "uhrfehler"
    /** Alle je erkannten falschen Uhren, je Zeile eine: für Aufnahmen, die erst später abgeschlossen werden. */
    internal const val FALSCHE_UHREN = "falsche_uhren"
}

private const val ZEIT_FALSCH = "zeit_falsch"

/** Ein Lauf: Eingaben und Aufnahmen senden, Rückmeldungen holen. Jeder Schritt ist wiederholbar. */
class Abgleich(
    private val db: Datenbank,
    private val dateien: Dateien,
    private val klient: ApiKlient,
    private val uhr: Uhr,
    private val sammlung: String,
    private val schwellen: Schwellen = Schwellen(),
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

        if ("results" in info.faehigkeiten) holeRueckmeldungen(info.letzte_rueckmeldung)
        if ("changes" in info.faehigkeiten) holeAenderungen(info.letzte_aenderung)
        if ("verkauf" in info.faehigkeiten && info.sammlung.zumAufloesen) holeVerkauf(info)
        vergissVerarbeitete(info)
        if ("images" in info.faehigkeiten) holeBilder()
        return Lauf(Ergebnis.FERTIG, if (zeitFalsch) ZEIT_FALSCH else abgewiesen)
    }

    /** Warum der Server Eingaben gar nicht erst angenommen hat. */
    private var abgewiesen: String? = null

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
        val datenbestand = info.datenbestand.take(KURZ)
        if (bisher != null && bisher != datenbestand) {
            leere(Quelle.RUECKMELDUNG, Ablage.SEIT_RUECKMELDUNG)
            leere(Quelle.AENDERUNG, Ablage.SEIT_AENDERUNG)
            listOf(Ablage.LISTEN, Ablage.VORSCHLAEGE, Ablage.BESONDERE).forEach { z.entferneMitTeilen(it) }
        }
        schreibe(Ablage.DATENBESTAND, datenbestand)
        db.schreibeLang(Ablage.INFO, VertragJson.encodeToString(Info.serializer(), info))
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
        val ereignisse = "events" in info.faehigkeiten && sendeEreignisse(info)
        var aufnahmen = false
        for (aufnahme in if ("captures" in info.faehigkeiten) z.aufnahmen() else emptyList()) {
            if (aufnahme.abgeschlossen == null || aufnahme.fertig || aufnahme.endgueltig) continue
            aufnahmen = sendeAufnahme(aufnahme, zweiterVersuch = false) || aufnahmen
        }
        return ereignisse || aufnahmen
    }

    private fun EreignisZeile.alsEreignis() = Ereignis(
        kennung, geraet, Zeit.text(zeit.wand), sammlung, art, Json.parseToJsonElement(daten) as JsonObject,
    )

    private suspend fun sendeEreignisse(info: Info): Boolean {
        // Neue zuerst: Was der Server schon einmal nicht genommen hat, hält sie nicht auf.
        var rest = z.ereignisse().filter { it.zustand == Zustand.WARTET && it.sammlung == sammlung }
            .sortedBy { it.grund != null }
        var hoechstens = EREIGNISSE_JE_STAPEL
        var zeitFalsch = false
        var wiederAbgewiesen = 0
        abgewiesen = null
        while (rest.isNotEmpty()) {
            val stapel = packe(rest, hoechstens, info.grenzen.json_bytes)
            val antwort = klient.ereignisse(stapel.map { it.alsEreignis() })
            if (antwort is Antwort.Abgelehnt && stoerung(antwort) == null) {
                // Der Server nimmt den Stapel als Ganzes nicht: teilen, bis das eine gefunden ist.
                if (stapel.size > 1) {
                    hoechstens = stapel.size / 2
                    continue
                }
                // Es bleibt für später liegen; Fotos und Rückmeldungen gehen trotzdem. Ans Ende
                // gestellt, kommt unter den Abgewiesenen jede wieder an die Reihe.
                val zeile = stapel.single()
                val ende = (z.letzteReihenfolge() ?: 0) + 1
                val grund = antwort.code?.take(KURZ)
                z.aendere(zeile.copy(grund = grund, meldung = antwort.meldung?.take(MELDUNG), reihenfolge = ende))
                abgewiesen = antwort.code
                rest = rest.drop(1)
                hoechstens = EREIGNISSE_JE_STAPEL
                // Nur erneute Versuche sind begrenzt.
                if (zeile.grund != null && ++wiederAbgewiesen >= schwellen.abgewieseneJeLauf) break
                continue
            }
            val ergebnisse = wert(antwort).ergebnisse
            val serverZeit = (antwort as Antwort.Erfolg).serverZeit ?: uhr.jetzt().wand
            for (ergebnis in ergebnisse) {
                val zeile = stapel.getOrNull(ergebnis.stelle) ?: continue
                // Schon da, nur mit der Zeit vor dem Berichtigen: Die Antwort war verloren gegangen.
                val schonDa = ergebnis.grund == "inhalt_abweichend" &&
                    z.lies(Ablage.BERICHTIGT + zeile.kennung) != null
                val neu = when {
                    schonDa || ergebnis.ergebnis == "angenommen" || ergebnis.ergebnis == "bekannt" -> {
                        // Danach sieht der Server manches anders: Verkaufsdaten neu holen.
                        z.entferne(Ablage.VERKAUF_GEHOLT)
                        zeile.copy(zustand = Zustand.GESENDET, grund = null, meldung = null, angenommenAm = serverZeit)
                    }
                    ergebnis.ergebnis != "abgelehnt" -> zeile
                    else -> zeile.copy(
                        zustand = if (ergebnis.grund in Werte.GRUENDE_ENDGUELTIG) Zustand.ABGELEHNT else zeile.zustand,
                        grund = ergebnis.grund?.take(KURZ),
                        meldung = ergebnis.meldung?.take(MELDUNG),
                    )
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
        z.aendere(aufnahme.copy(endgueltig = true, grund = grund?.take(KURZ) ?: "antwort_unlesbar"))
        return false
    }

    /** Ein Foto, das der Server nie nimmt: Der Mensch kann den Rest ohne es abschließen. */
    private suspend fun abgelehnt(aufnahme: AufnahmeZeile, bild: BildZeile, grund: String?): Boolean {
        schreibe(Ablage.ABGELEHNTES_BILD + aufnahme.id, bild.id)
        return endgueltig(aufnahme, grund)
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
            val datei = bild.datei?.let(::File)?.takeIf { it.exists() }
                ?: return abgelehnt(aufnahme, bild, "datei_fehlt")
            val antwort = klient.bildHochladen(aufnahme.id, bild.id, datei, bild.sha256)
            val falsch = when (antwort) {
                is Antwort.Erfolg -> antwort.wert.sha256 != bild.sha256
                else -> {
                    stoerung(antwort)?.let { throw Abbruch(it) }
                    val abgelehnt = antwort as Antwort.Abgelehnt
                    if (abgelehnt.status == 404) return vonVorn(aufnahme, zweiterVersuch)
                    if (abgelehnt.code != "pruefsumme_falsch") return abgelehnt(aufnahme, bild, abgelehnt.code)
                    true
                }
            }
            if (falsch) {
                // Kann bei der Übertragung passiert sein: ein paar Mal wiederholen.
                val versuche = aufnahme.versuche + 1
                aufnahme = aufnahme.copy(versuche = versuche, grund = "pruefsumme_falsch")
                z.aendere(aufnahme)
                if (versuche >= schwellen.pruefsummeVersuche) return abgelehnt(aufnahme, bild, "pruefsumme_falsch")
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
                bilder.map {
                    BildAngabe(
                        it.id, it.sha256, Zeit.text(it.aufgenommen.wand), it.seite, it.barcode,
                        naechster_boden = z.lies(Ablage.BODEN + it.id) != null,
                    )
                },
                Zeit.text(requireNotNull(aufnahme.abgeschlossen).wand),
            ),
        )
        if (antwort is Antwort.Erfolg && antwort.wert.stand == "abgeschlossen") return fertig(aufnahme, bilder)
        if (antwort is Antwort.Erfolg) throw Abbruch(Lauf(Ergebnis.SPAETER, "antwort_unlesbar"))
        stoerung(antwort)?.let { throw Abbruch(it) }
        val abgelehnt = antwort as Antwort.Abgelehnt
        return when {
            abgelehnt.code == ZEIT_FALSCH -> wegenUhr(aufnahme)
            abgelehnt.status == 404 -> vonVorn(aufnahme, zweiterVersuch)
            abgelehnt.code == "konflikt" -> {
                // Etwa ging die Antwort verloren, und inzwischen ist der Abschluss ein anderer.
                val stand = wert(klient.aufnahmeStand(aufnahme.id))
                if (stand.stand == "abgeschlossen" && bilder.all { it.id in stand.bilder }) {
                    fertig(aufnahme, bilder)
                } else {
                    endgueltig(aufnahme, abgelehnt.code)
                }
            }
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

    /** Erst jetzt ist alles bestätigt: Die Originale dürfen weg, die Vorschauen bleiben. */
    private suspend fun fertig(aufnahme: AufnahmeZeile, bilder: List<BildZeile>): Boolean {
        z.aendere(aufnahme.copy(fertig = true, grund = null))
        // Ein Nachfoto ändert die Verkaufslisten: Die am Handy gelten nicht mehr als frisch.
        if (aufnahme.exemplar != null) z.entferne(Ablage.VERKAUF_GEHOLT)
        for (bild in bilder) {
            z.aendere(bild.copy(datei = null, hochgeladen = true))
            bild.datei?.let { File(it).delete() }
        }
        return false
    }

    private suspend fun merkeUhrfehler(serverZeit: Long) {
        val jetzt = uhr.jetzt()
        if (jetzt.wand - serverZeit <= Uhrkorrektur.RICHTIG) return
        val fehler = Uhrfehler(jetzt.wand - serverZeit, jetzt.basis, jetzt.start)
        schreibe(Ablage.UHRFEHLER, fehler.alsText())
        fun betroffen(zeit: Zeitstempel) = Uhrkorrektur.betroffen(zeit, jetzt, serverZeit)
        // Offene Aufnahmen können aus einem früheren Start stammen: auch deren Uhr merken. Im
        // laufenden Start nicht, dort sagt die Laufzeit später genau, um wie viel sie falsch ging.
        val fruehere = z.aufnahmen().filter { it.abgeschlossen == null }
            .flatMap { a -> listOf(a.begonnen) + z.bilder(a.id).map { it.aufgenommen } }
            .filter { it.start != jetzt.start }
            .mapNotNull { zeit -> betroffen(zeit)?.let { Uhrfehler(it, zeit.basis, zeit.start) } }
        // Gleich auch für später: Eine zweite falsche Uhr überschreibt die erste.
        merkeFalscheUhren(listOf(fehler) + fruehere)
        for (e in z.ereignisse().filter { it.zustand == Zustand.WARTET && it.abweichung == null }) {
            betroffen(e.zeit)?.let { z.aendere(e.copy(abweichung = it)) }
        }
        // Offene Aufnahmen werden erst nach dem Abschluss berichtigt.
        for (a in z.aufnahmen().filter { !it.fertig && it.abgeschlossen != null && it.abweichung == null }) {
            val zeiten = listOfNotNull(a.begonnen, a.abgeschlossen) + z.bilder(a.id).map { it.aufgenommen }
            zeiten.firstNotNullOfOrNull(::betroffen)?.let { z.aendere(a.copy(abweichung = it)) }
        }
    }

    private suspend fun merkeFalscheUhren(neue: List<Uhrfehler>) =
        schreibeUhren(Uhrkorrektur.dazu(Uhrkorrektur.liesUhren(z.lies(Ablage.FALSCHE_UHREN)), neue))

    private suspend fun schreibeUhren(uhren: List<Uhrfehler>) =
        schreibe(Ablage.FALSCHE_UHREN, uhren.joinToString("\n") { it.alsText() })

    private suspend fun uhrfehler(): Uhrfehler? = z.lies(Ablage.UHRFEHLER)?.let(Uhrfehler::lies)

    /** Nach dem Richtigstellen: allen noch nicht gespeicherten Zeitpunkten die Abweichung abziehen. */
    private suspend fun berichtigeUhr(serverZeit: Long) = db.withTransaction {
        // Als Ganzes: Ein Abschluss dazwischen sähe die falsche Uhr noch nicht.
        val jetzt = uhr.jetzt()
        if (!Uhrkorrektur.istRichtig(jetzt, serverZeit)) return@withTransaction
        val fehler = uhrfehler()
        val ereignisse = z.ereignisse().filter { it.zustand == Zustand.WARTET }
        val aufnahmen = z.aufnahmen().filter { !it.fertig }
        val anlass = fehler != null || ereignisse.any { it.grund == ZEIT_FALSCH || it.abweichung != null } ||
            aufnahmen.any { it.grund == ZEIT_FALSCH || it.abweichung != null }
        if (!anlass) return@withTransaction

        val zeiten = ereignisse.map { it.zeit } + aufnahmen.flatMap { a ->
            listOfNotNull(a.begonnen, a.abgeschlossen) + z.bilder(a.id).map { it.aufgenommen }
        }
        val bekannte = Uhrkorrektur.dazu(
            Uhrkorrektur.liesUhren(z.lies(Ablage.FALSCHE_UHREN)), Uhrkorrektur.falsche(zeiten, jetzt, fehler),
        )
        // Steht die Uhr von jetzt selbst darunter und ist sie richtig, ging die des Servers nach:
        // Was mit derselben Abweichung als falsch gilt, war es nie.
        fun irrtum(abweichung: Long) = Uhrkorrektur.unentschieden(abweichung, bekannte, jetzt)
        schreibeUhren(bekannte.filterNot { irrtum(it.abweichung) })
        val gemessen = fehler?.takeUnless { irrtum(it.abweichung) }

        fun neu(zeit: Zeitstempel, abweichung: Long?) = Zeitstempel(
            Uhrkorrektur.berichtige(zeit, abweichung?.takeUnless(::irrtum), jetzt, gemessen),
            jetzt.basis, jetzt.start,
        )
        for (e in ereignisse) {
            val grund = e.grund.takeIf { it != ZEIT_FALSCH }
            val zeit = neu(e.zeit, e.abweichung)
            if (zeit.wand != e.zeit.wand) schreibe(Ablage.BERICHTIGT + e.kennung, "")
            z.aendere(e.copy(zeit = zeit, abweichung = null, grund = grund))
        }
        // Eine offene Aufnahme bleibt, wie sie ist: Ihre Zeiten sagen, welches Foto das neuere ist.
        for (a in aufnahmen.filter { it.abgeschlossen != null }) {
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
        // Auch die übrigen Spalten dürfen keine Zeile sprengen.
        val schluessel = kennung.takeIf { it.length <= KURZ } ?: Dateien.sha256(kennung.toByteArray())
        if (daten == null) {
            z.loescheEintrag(quelle, art.take(KURZ), schluessel)
        } else {
            val neu = quelle == Quelle.RUECKMELDUNG
            val text = speicherbar(daten) ?: ABGEWIESEN
            z.setze(EintragZeile(quelle, art.take(KURZ), schluessel, nummer, zeitpunkt.take(KURZ), text, neu))
        }
    }

    /** null, wenn sich der Eintrag am Handy nicht mehr lesen ließe: zu tief geschachtelt oder zu groß. */
    private fun speicherbar(daten: JsonObject): String? {
        // Ebene für Ebene, ohne Rekursion: Sie ist es, die an der Tiefe scheitert.
        var ebene: List<JsonElement> = listOf(daten)
        var tiefe = 0
        while (ebene.isNotEmpty()) {
            if (++tiefe > schwellen.eintragTiefe) return null
            ebene = ebene.flatMap { (it as? JsonObject)?.values ?: it as JsonArray }
                .filter { it is JsonObject || it is JsonArray }
        }
        return daten.toString().takeIf { it.toByteArray().size <= schwellen.eintragBytes }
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

    /** Nur, wenn sich etwas getan haben kann; Regeln des Servers wirken auch ohne neuen Stand. */
    private suspend fun holeVerkauf(info: Info) {
        val marke = "${info.stand}|${info.datenbestand}".take(KURZ)
        val geholt = z.lies(Ablage.VERKAUF_GEHOLT)?.toLongOrNull()
        val frisch = geholt != null && uhr.jetzt().wand - geholt in 0 until schwellen.verkaufMinuten * 60_000L
        if (frisch && marke == z.lies(Ablage.VERKAUF_MARKE)) return
        val eintraege = mutableListOf<VerkaufsVorschlag>()
        var ab: String? = null
        var stand: String? = null
        do {
            val seite = wert(klient.vorschlaege(ab))
            eintraege += seite.eintraege
            stand = seite.stand
            ab = seite.weiter.takeIf { seite.eintraege.isNotEmpty() }
        } while (ab != null && eintraege.size < schwellen.vorschlaegeHoechstens)
        val listen = wert(klient.isbnListen())
        val besondere = wert(klient.besondere())
        db.schreibeLang(
            Ablage.VORSCHLAEGE,
            VertragJson.encodeToString(VerkaufsVorschlaege.serializer(), VerkaufsVorschlaege(stand, eintraege, ab)),
        )
        db.schreibeLang(Ablage.LISTEN, VertragJson.encodeToString(IsbnListen.serializer(), listen))
        db.schreibeLang(Ablage.BESONDERE, VertragJson.encodeToString(Besondere.serializer(), besondere))
        schreibe(Ablage.VERKAUF_MARKE, marke)
        schreibe(Ablage.VERKAUF_GEHOLT, uhr.jetzt().wand.toString())
    }

    /**
     * Die Rückenbilder zu allem, was am Handy liegt, damit auch ohne Netz etwas zu sehen ist.
     * Gelingt eines nicht, fehlt nur dieses Bild; ohne Verbindung wartet der Rest auf den nächsten Lauf.
     */
    private suspend fun holeBilder() {
        val texte = z.eintraege().map { it.daten } +
            listOfNotNull(db.liesLang(Ablage.BESONDERE), db.liesLang(Ablage.VORSCHLAEGE))
        val summen = LinkedHashSet<String>()
        texte.forEach { rueckenbilder(Json.parseToJsonElement(it), summen) }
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
            // stand ist der Beginn des Laufs, vor dem Lesen der Ereignisse. Der Date-Kopf kennt nur
            // ganze Sekunden: Erst ab der folgenden ist sicher, dass der Lauf danach begann.
            if (e.zustand == Zustand.GESENDET && stand >= angenommen + 1_000) {
                z.loescheEreignis(e.kennung)
                z.entferne(Ablage.BERICHTIGT + e.kennung)
            }
        }
    }

    /** Alle Rückenbilder in einer Antwort; die Prüfsumme kann so nur Hex sein. */
    private fun rueckenbilder(element: JsonElement, gefunden: MutableSet<String>) {
        when (element) {
            is JsonObject -> element.forEach { (name, wert) ->
                if (name in RUECKEN_FELDER && wert is JsonPrimitive && wert.isString && PRUEFSUMME.matches(wert.content)) {
                    gefunden += wert.content
                } else {
                    rueckenbilder(wert, gefunden)
                }
            }
            is JsonArray -> element.forEach { rueckenbilder(it, gefunden) }
            else -> {}
        }
    }

    private companion object {
        /** Grenze des Vertrags für einen Stapel. */
        const val EREIGNISSE_JE_STAPEL = 500

        /** Höchstlänge kurzer Werte vom Server: Kennungen, Gründe, Zeiten. */
        const val KURZ = 200

        /** Höchstlänge einer Meldung; so viel lässt der Vertrag zu. */
        const val MELDUNG = 500
        val PRUEFSUMME = Regex("[0-9a-f]{64}")

        /** Felder des Vertrags, die ein Rückenbild nennen. */
        val RUECKEN_FELDER = setOf("ruecken_bild", "ruecken_bild_vorher", "ruecken_bild_nachher")
    }
}
