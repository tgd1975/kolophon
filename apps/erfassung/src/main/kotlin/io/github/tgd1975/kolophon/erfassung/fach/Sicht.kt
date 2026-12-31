package io.github.tgd1975.kolophon.erfassung.fach

import io.github.tgd1975.kolophon.api.Werte
import io.github.tgd1975.kolophon.api.Ausgabe
import io.github.tgd1975.kolophon.api.BesonderesBuch
import io.github.tgd1975.kolophon.api.BuchMeldung
import io.github.tgd1975.kolophon.api.Exemplar
import io.github.tgd1975.kolophon.api.IsbnListe
import io.github.tgd1975.kolophon.api.Kandidat
import io.github.tgd1975.kolophon.api.Standort
import io.github.tgd1975.kolophon.api.VertragJson
import io.github.tgd1975.kolophon.api.Zeit
import io.github.tgd1975.kolophon.erfassung.daten.BildZeile
import io.github.tgd1975.kolophon.erfassung.daten.EintragZeile
import io.github.tgd1975.kolophon.erfassung.daten.EreignisZeile
import io.github.tgd1975.kolophon.erfassung.daten.Quelle
import io.github.tgd1975.kolophon.erfassung.daten.Zustand
import kotlinx.serialization.DeserializationStrategy
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.JsonNull
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.booleanOrNull
import kotlinx.serialization.json.contentOrNull
import kotlinx.serialization.json.jsonArray
import kotlinx.serialization.json.jsonObject
import kotlinx.serialization.json.jsonPrimitive

/** Ein Buch, wie es die App zeigt: Stand des Servers, darüber die eigenen Eingaben. */
data class Buch(
    val exemplar: String,
    val aufnahme: String?,
    val standort: Standort,
    val erkennung: String,
    val bestaetigt: Boolean = false,
    val titel: String? = null,
    val autor: String? = null,
    val verlag: String? = null,
    val sprache: String? = null,
    val isbn: String? = null,
    val ausgabe: Kandidat? = null,
    val vorschlaege: List<Kandidat> = emptyList(),
    val vorgemerkt: Boolean = false,
    val entscheidung: String? = null,
    val status: String? = null,
    val paket: String? = null,
    val angenommen: Boolean? = null,
    val zustand: String? = null,
    val signiert: Boolean? = null,
    val widmung: String? = null,
    val rueckenBild: String? = null,
    /** Ein Mensch hat etwas berichtigt, eben oder schon verarbeitet. */
    val korrigiert: Boolean = false,
    /** Weitere eigene Korrekturen, Feld und Wert als Text. */
    val korrekturen: Map<String, String> = emptyMap(),
    /** Eine eigene Eingabe ist noch nicht beim Server. */
    val ausstehend: Boolean = false,
) {
    /** Gesperrt und noch ohne Entscheidung. */
    val unentschieden: Boolean get() = vorgemerkt && entscheidung == null
}

/**
 * Die Ausgabe, die eine Freigabe bestätigt, sonst null („nur gesehen"). Unsicheres bestätigt niemand
 * nebenbei. Bestätigtes braucht es nicht, und über einer Korrektur läge die Bestätigung als jüngere.
 */
fun ausgabeZurFreigabe(buch: Buch): String? =
    buch.ausgabe?.ausgabe?.takeIf { !buch.bestaetigt && !buch.korrigiert && buch.erkennung == "sicher" }

/** Die Reihenfolge des Vertrags: Kasten, Boden, Reihe, Position, Kennung; Leeres zuerst. */
val nachStandort: Comparator<Buch> = compareBy<Buch>(
    { it.standort.kasten }, { it.standort.boden.orEmpty() }, { it.standort.reihe ?: 0 },
    { it.standort.position ?: 0 }, { it.exemplar },
)

/** Die Eingaben, die noch gelten, die ältesten zuerst: je Angabe gewinnt die jüngste. */
private fun geltende(ereignisse: List<EreignisZeile>): List<Pair<EreignisZeile, JsonObject>> =
    ereignisse.filter { it.zustand != Zustand.ABGELEHNT }
        .sortedWith(compareBy({ it.zeit.wand }, { it.kennung }))
        .map { it to Json.parseToJsonElement(it.daten).jsonObject }

private fun JsonObject.text(name: String): String? =
    (get(name) as? JsonPrimitive)?.takeIf { it != JsonNull }?.contentOrNull

private fun <T> lies(leser: DeserializationStrategy<T>, daten: String): T? =
    runCatching { VertragJson.decodeFromString(leser, daten) }.getOrNull()

/** quelle der Ausgabe, die die Pipeline aus Korrekturen ableitet. */
private const val VON_HAND = "hand"

object Sicht {
    fun buecher(
        eintraege: List<EintragZeile>,
        ereignisse: List<EreignisZeile>,
        bilder: List<BildZeile> = emptyList(),
    ): Map<String, Buch> {
        val ausgaben = eintraege.filter { it.quelle == Quelle.AENDERUNG && it.art == "ausgabe" }
            .mapNotNull { lies(Ausgabe.serializer(), it.daten) }
            .associateBy { it.ausgabe }
        val buecher = LinkedHashMap<String, Buch>()
        val gemeldet = HashMap<String, Long>()
        for (e in eintraege.filter { it.quelle == Quelle.RUECKMELDUNG && it.art == "buch" }) {
            val m = lies(BuchMeldung.serializer(), e.daten) ?: continue
            gemeldet[m.exemplar] = millis(e.zeitpunkt)
            buecher[m.exemplar] = ausMeldung(m)
        }
        for (e in eintraege.filter { it.quelle == Quelle.AENDERUNG && it.art == "exemplar" }) {
            val x = lies(Exemplar.serializer(), e.daten) ?: continue
            val bisher = buecher[x.exemplar]
            val neuer = bisher == null || millis(e.zeitpunkt) >= (gemeldet[x.exemplar] ?: 0)
            buecher[x.exemplar] = mitExemplar(bisher, x, x.ausgabe?.let(ausgaben::get), neuer)
        }
        for ((zeile, daten) in geltende(ereignisse)) wende(buecher, zeile, daten, bilder)
        return buecher
    }

    private fun millis(zeit: String) = runCatching { Zeit.millis(zeit) }.getOrDefault(0)

    private fun ausMeldung(m: BuchMeldung) = Buch(
        exemplar = m.exemplar, aufnahme = m.aufnahme, standort = m.standort, erkennung = m.erkennung,
        bestaetigt = m.bestaetigt,
        titel = m.ausgabe?.titel ?: m.titel,
        autor = m.ausgabe?.autoren?.joinToString(", ")?.ifEmpty { null } ?: m.autor,
        verlag = m.ausgabe?.verlag ?: m.verlag,
        sprache = m.ausgabe?.sprache ?: m.sprache,
        isbn = m.ausgabe?.isbn,
        ausgabe = m.ausgabe, vorschlaege = m.vorschlaege, vorgemerkt = m.vorgemerkt, rueckenBild = m.ruecken_bild,
        korrigiert = m.ausgabe?.quelle == VON_HAND,
    )

    private fun mitExemplar(bisher: Buch?, x: Exemplar, a: Ausgabe?, neuer: Boolean): Buch {
        val basis = bisher ?: Buch(x.exemplar, x.aufnahme, x.standort, x.erkennung)
        val autor = a?.autoren?.joinToString(", ")?.ifEmpty { null }
        return basis.copy(
            standort = if (neuer) x.standort else basis.standort,
            bestaetigt = if (neuer) x.bestaetigt else basis.bestaetigt,
            vorgemerkt = if (neuer) x.vorgemerkt else basis.vorgemerkt,
            titel = a?.titel ?: basis.titel ?: x.gelesen.titel,
            autor = autor ?: basis.autor ?: x.gelesen.autor,
            verlag = a?.verlag ?: basis.verlag ?: x.gelesen.verlag,
            sprache = a?.sprache ?: basis.sprache ?: x.gelesen.sprache,
            isbn = x.isbn_gescannt ?: a?.isbn ?: basis.isbn,
            entscheidung = x.entscheidung,
            status = x.status,
            paket = x.paket,
            angenommen = x.angenommen,
            zustand = x.zustand,
            signiert = x.signiert,
            widmung = x.widmung,
            rueckenBild = x.ruecken_bild ?: basis.rueckenBild,
            // Eine andere Ausgabe als die gemeldete heißt: Jemand hat schon gewählt oder berichtigt.
            korrigiert = basis.korrigiert || a?.quelle == VON_HAND ||
                x.ausgabe != null && basis.ausgabe != null && x.ausgabe != basis.ausgabe.ausgabe,
        )
    }

    private fun wende(
        buecher: MutableMap<String, Buch>,
        zeile: EreignisZeile,
        daten: JsonObject,
        bilder: List<BildZeile>,
    ) {
        fun aendere(exemplar: String?, neu: (Buch) -> Buch) {
            val buch = buecher[exemplar ?: return] ?: return
            buecher[exemplar] = neu(buch).copy(ausstehend = buch.ausstehend || zeile.zustand == Zustand.WARTET)
        }
        val exemplar = daten.text("exemplar")
        when (zeile.art) {
            "ausgabe_bestaetigt" -> aendere(exemplar) { bestaetige(it, daten.text("ausgabe")) }
            "angabe_korrigiert" -> aendere(exemplar) { korrigiere(it, daten).copy(korrigiert = true) }
            "isbn_gescannt" -> aendere(exemplar) { it.copy(isbn = daten.text("isbn")) }
            "freigegeben" -> daten["exemplare"]?.jsonArray?.forEach { eintrag ->
                val gesehen = eintrag.jsonObject
                aendere(gesehen.text("exemplar")) { buch ->
                    gesehen.text("ausgabe")?.let { bestaetige(buch, it) } ?: buch
                }
            }
            "vorgemerkt" -> (exemplar?.let(::listOf) ?: imBild(buecher, bilder, daten.text("bild"))).forEach {
                aendere(it) { buch -> buch.copy(vorgemerkt = true, entscheidung = null) }
            }
            "entscheidung_besonders" -> aendere(exemplar) {
                val entscheidung = daten.text("entscheidung")
                it.copy(entscheidung = entscheidung, vorgemerkt = entscheidung != "doch_verkaufen")
            }
            "status_geaendert" -> aendere(exemplar) { it.copy(status = daten.text("status")) }
            "standort_geaendert" -> aendere(exemplar) { buch ->
                val neu = daten["standort"]?.let { VertragJson.decodeFromJsonElement(Standort.serializer(), it) }
                buch.copy(standort = neu ?: buch.standort)
            }
            "ankauf_gemeldet" -> aendere(exemplar) {
                it.copy(angenommen = (daten["angenommen"] as? JsonPrimitive)?.booleanOrNull)
            }
            "paket_zugeordnet" -> aendere(exemplar) { it.copy(paket = daten.text("paket")) }
        }
    }

    /**
     * Die Bücher einer Vormerkung im Foto. Näherung: Welcher Rücken an der Stelle steht, weiß erst
     * der Server. Bis dahin trifft sie die ganze Aufnahme; das sperrt eher zu viel.
     */
    private fun imBild(buecher: Map<String, Buch>, bilder: List<BildZeile>, bild: String?): List<String> {
        val aufnahme = bilder.firstOrNull { it.id == bild }?.aufnahme ?: return emptyList()
        return buecher.values.filter { it.aufnahme == aufnahme }.map { it.exemplar }
    }

    private fun bestaetige(buch: Buch, ausgabe: String?): Buch {
        val gewaehlt = (listOfNotNull(buch.ausgabe) + buch.vorschlaege).firstOrNull { it.ausgabe == ausgabe }
            ?: return buch.copy(bestaetigt = true)
        return buch.copy(
            bestaetigt = true, ausgabe = gewaehlt,
            titel = gewaehlt.titel ?: buch.titel,
            autor = gewaehlt.autoren.joinToString(", ").ifEmpty { null } ?: buch.autor,
            verlag = gewaehlt.verlag ?: buch.verlag,
            sprache = gewaehlt.sprache ?: buch.sprache,
            isbn = gewaehlt.isbn ?: buch.isbn,
        )
    }

    private fun korrigiere(buch: Buch, daten: JsonObject): Buch {
        val feld = daten.text("feld") ?: return buch
        val wert = daten["wert"]
        val text = when (wert) {
            is JsonArray -> wert.joinToString(", ") { it.jsonPrimitive.content }.ifEmpty { null }
            else -> daten.text("wert")
        }
        return when (feld) {
            "titel" -> buch.copy(titel = text)
            "autoren" -> buch.copy(autor = text)
            "verlag" -> buch.copy(verlag = text)
            "sprache" -> buch.copy(sprache = text)
            "isbn" -> buch.copy(isbn = text)
            "zustand" -> buch.copy(zustand = text)
            "widmung" -> buch.copy(widmung = text)
            "signiert" -> buch.copy(signiert = (wert as? JsonPrimitive)?.booleanOrNull)
            else -> buch.copy(korrekturen = buch.korrekturen + (feld to (text ?: "")))
        }
    }

    /**
     * Bücher, die wegen einer eigenen, noch nicht verarbeiteten Eingabe aus Listen, Paketen und
     * Vorschlägen verschwinden. Dieselben Arten wie beim Server; er entscheidet, was gilt.
     */
    fun nichtImVerkauf(
        ereignisse: List<EreignisZeile>,
        bilder: List<BildZeile>,
        buecher: Map<String, Buch>,
    ): Set<String> {
        val ohne = mutableSetOf<String>()
        for ((zeile, daten) in geltende(ereignisse)) {
            val exemplar = daten.text("exemplar")
            val trifft = when (zeile.art) {
                "vorgemerkt", "ankauf_gemeldet" -> true
                "entscheidung_besonders" -> daten.text("entscheidung") != "doch_verkaufen"
                "status_geaendert" -> daten.text("status") != "verkaufen"
                else -> false
            }
            if (!trifft) continue
            if (exemplar != null) ohne += exemplar else ohne += imBild(buecher, bilder, daten.text("bild"))
        }
        return ohne
    }

    /** ISBN-Listen ohne diese und ohne gesperrte Bücher; leere Listen entfallen. */
    fun listen(listen: List<IsbnListe>, ohne: Set<String>, buecher: Map<String, Buch>): List<IsbnListe> =
        // Doppeltes vom Server erscheint nur einmal; die Listen am Bildschirm brauchen das.
        listen.distinctBy { it.liste to it.weg }.map { liste ->
            liste.copy(
                eintraege = liste.eintraege.distinctBy { it.exemplar }.filter {
                    it.exemplar !in ohne && buecher[it.exemplar]?.vorgemerkt != true
                },
            )
        }.filter { it.eintraege.isNotEmpty() }

    /** Besondere Bücher mit den eigenen Entscheidungen darüber. */
    fun besondere(buecher: List<BesonderesBuch>, ereignisse: List<EreignisZeile>): List<BesonderesBuch> {
        val nachExemplar = geltende(ereignisse).groupBy { it.second.text("exemplar") }
        return buecher.map { buch ->
            nachExemplar[buch.exemplar].orEmpty().fold(buch) { bisher, (zeile, daten) ->
                when (zeile.art) {
                    "entscheidung_besonders" -> bisher.copy(
                        entscheidung = daten.text("entscheidung"),
                        entschieden = Zeit.text(zeile.zeit.wand),
                        notiz = daten.text("notiz"),
                    )
                    "vorgemerkt" -> bisher.copy(entscheidung = null, entschieden = null, notiz = null)
                    else -> bisher
                }
            }
        }
    }
}

/** Stände, die der Status-Dialog ausgraut: dieselbe Tabelle wie beim Server, damit niemand etwas wählt, das er ablehnt. */
fun gesperrteStatus(buch: Buch, zumAufloesen: Boolean): Set<String> = when {
    // Abgegeben nimmt nur ein Mensch zurück, und nur auf offen.
    // Eine Bibliothek kennt nur vorhanden und abgegeben, dort bleibt der Weg zurück offen.
    zumAufloesen && buch.status == "abgegeben" -> Werte.STATUS.toSet() - "offen"
    !buch.vorgemerkt -> emptySet()
    buch.entscheidung == null -> setOf("verkaufen", "spenden", "antiquariat", "abgegeben")
    else -> setOf("verkaufen")
}
