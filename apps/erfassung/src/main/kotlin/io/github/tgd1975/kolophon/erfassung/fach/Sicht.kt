package io.github.tgd1975.kolophon.erfassung.fach

import io.github.tgd1975.kolophon.api.Werte
import io.github.tgd1975.kolophon.api.Ausgabe
import io.github.tgd1975.kolophon.api.BesonderesBuch
import io.github.tgd1975.kolophon.api.BuchMeldung
import io.github.tgd1975.kolophon.api.VormerkungsMeldung
import io.github.tgd1975.kolophon.api.KastenMeldung
import io.github.tgd1975.kolophon.api.FotoMeldung
import io.github.tgd1975.kolophon.api.BodenMeldung
import io.github.tgd1975.kolophon.api.Exemplar
import io.github.tgd1975.kolophon.api.IsbnListe
import io.github.tgd1975.kolophon.api.Kandidat
import io.github.tgd1975.kolophon.api.Standort
import io.github.tgd1975.kolophon.api.UmstellfrageMeldung
import io.github.tgd1975.kolophon.api.Umstellung
import io.github.tgd1975.kolophon.api.VerkaufsVorschlag
import io.github.tgd1975.kolophon.api.VertragJson
import io.github.tgd1975.kolophon.api.Zeit
import io.github.tgd1975.kolophon.erfassung.daten.ABGEWIESEN
import io.github.tgd1975.kolophon.erfassung.daten.AufnahmeZeile
import io.github.tgd1975.kolophon.erfassung.daten.BildZeile
import io.github.tgd1975.kolophon.erfassung.daten.EintragZeile
import io.github.tgd1975.kolophon.erfassung.daten.EreignisZeile
import io.github.tgd1975.kolophon.erfassung.daten.Quelle
import io.github.tgd1975.kolophon.erfassung.daten.Zustand
import kotlinx.serialization.DeserializationStrategy
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.JsonElement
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
    /** Der Katalog hat mehr Treffer, als abgerufen oder gezeigt wurden. */
    val mehrAusgaben: Boolean = false,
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
    /** Je Feld der Text, mit dem die Korrektur beginnt; Listen je Zeile ein Eintrag. */
    val vorgaben: Map<String, String> = emptyMap(),
    /** Alle bekannten Arten der Gründe, weshalb das Buch gesperrt ist. */
    val gruende: Set<String> = emptySet(),
    /** Weitere eigene Korrekturen, Feld und Wert als Text. */
    val korrekturen: Map<String, String> = emptyMap(),
    /** Eine eigene Eingabe ist noch nicht beim Server. */
    val ausstehend: Boolean = false,
    /** Das jüngste Umstellen, das die App noch zeigt. */
    val umgestellt: Umstellung? = null,
    /** „Doch zwei Bücher“ ist gemeldet; das zweite gibt es erst nach dem nächsten Lauf. */
    val getrennt: Boolean = false,
    /** Plätze, an denen es stand, bevor eine eigene Eingabe es am Handy weggestellt hat. */
    val frueherePlaetze: Set<Standort> = emptySet(),
) {
    /** Gesperrt und noch ohne Entscheidung. */
    val unentschieden: Boolean get() = vorgemerkt && entscheidung == null

    /** Vorschläge sind da, aber noch keine Ausgabe: Ein Mensch wählt, auch bei „sicher“. */
    val ausgabeOffen: Boolean get() = !bestaetigt && ausgabe == null && vorschlaege.isNotEmpty()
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

private const val SCAN = "isbn_gescannt"
private const val AUSGABE = "ausgabe"

/** Stände, bei denen noch niemand anders entschieden hat; ein ungeprüftes Buch ist „offen“. */
private val IM_VERKAUF = setOf("offen", "verkaufen")

object Sicht {
    fun buecher(
        eintraege: List<EintragZeile>,
        ereignisse: List<EreignisZeile>,
        bilder: List<BildZeile> = emptyList(),
        besondere: List<BesonderesBuch> = emptyList(),
        aufnahmen: List<AufnahmeZeile> = emptyList(),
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
        for (b in besondere) {
            val buch = buecher[b.exemplar] ?: continue
            buecher[b.exemplar] = buch.copy(gruende = b.gruende.map { it.art_des_werts }.toSet())
        }
        val fotos = Fotos(bilder, aufnahmen, eintraege)
        for ((zeile, daten) in geltende(ereignisse)) wende(buecher, zeile, daten, fotos)
        return buecher
    }

    private fun millis(zeit: String) = runCatching { Zeit.millis(zeit) }.getOrDefault(0)

    /** Ohne Angabe fällt das Feld weg. */
    private fun Map<String, String>.mit(vararg felder: Pair<String, String?>): Map<String, String> {
        val neu = toMutableMap()
        for ((feld, wert) in felder) if (wert.isNullOrEmpty()) neu.remove(feld) else neu[feld] = wert
        return neu
    }

    /** Nur was da ist, überschreibt. */
    private fun Map<String, String>.ergaenzt(vararg felder: Pair<String, String?>) =
        mit(*felder.filter { !it.second.isNullOrEmpty() }.toTypedArray())

    private fun felder(k: Kandidat) = arrayOf(
        "autoren" to k.autoren.joinToString("\n"), "titel" to k.titel, "verlag" to k.verlag, "auflage" to k.auflage,
        "erscheinungsjahr" to k.erscheinungsjahr?.toString(), "isbn" to k.isbn, "sprache" to k.sprache,
    )

    private fun felder(a: Ausgabe) = arrayOf(
        "autoren" to a.autoren.joinToString("\n"), "uebersetzer" to a.uebersetzer.joinToString("\n"),
        "illustratoren" to a.illustratoren.joinToString("\n"), "titel" to a.titel,
        "originaltitel" to a.originaltitel, "originalsprache" to a.originalsprache, "reihe" to a.reihe,
        "band" to a.band, "verlag" to a.verlag, "auflage" to a.auflage,
        "erscheinungsjahr" to a.erscheinungsjahr?.toString(), "druckjahr" to a.druckjahr?.toString(),
        "isbn" to a.isbn, "sprache" to a.sprache,
    )

    private fun jaNein(wert: Boolean?) = wert?.let { if (it) "ja" else "nein" }

    private fun ausMeldung(m: BuchMeldung): Buch {
        val gelesen = emptyMap<String, String>()
            .mit("titel" to m.titel, "autoren" to m.autor, "verlag" to m.verlag, "sprache" to m.sprache)
        val k = m.ausgabe
        // Was ein Mensch geleert hat (quelle hand), füllt nichts Gelesenes wieder auf.
        val vonHand = k?.quelle == VON_HAND
        fun <T> waehle(ausgabe: T?, sonst: T?) = if (vonHand) ausgabe else ausgabe ?: sonst
        return Buch(
            exemplar = m.exemplar, aufnahme = m.aufnahme, standort = m.standort, erkennung = m.erkennung,
            bestaetigt = m.bestaetigt,
            titel = waehle(k?.titel, m.titel),
            autor = waehle(k?.autoren?.joinToString(", ")?.ifEmpty { null }, m.autor),
            verlag = waehle(k?.verlag, m.verlag),
            sprache = waehle(k?.sprache, m.sprache),
            isbn = k?.isbn,
            ausgabe = k, vorschlaege = m.vorschlaege, mehrAusgaben = m.mehr_ausgaben, vorgemerkt = m.vorgemerkt, rueckenBild = m.ruecken_bild,
            umgestellt = m.umgestellt,
            korrigiert = vonHand,
            vorgaben = when {
                k == null -> gelesen
                vonHand -> gelesen.mit(*felder(k))
                else -> gelesen.ergaenzt(*felder(k))
            },
        )
    }

    private fun mitExemplar(bisher: Buch?, x: Exemplar, a: Ausgabe?, neuer: Boolean): Buch {
        val basis = bisher ?: Buch(x.exemplar, x.aufnahme, x.standort, x.erkennung)
        val vonHand = a?.quelle == VON_HAND
        fun <T> waehle(ausgabe: T?, bisher: T?, gelesen: T?) = if (vonHand) ausgabe else ausgabe ?: bisher ?: gelesen
        var vorgaben = emptyMap<String, String>().mit(
            "titel" to x.gelesen.titel, "autoren" to x.gelesen.autor, "verlag" to x.gelesen.verlag,
            "sprache" to x.gelesen.sprache,
        ) + basis.vorgaben
        if (a != null) vorgaben = if (vonHand) vorgaben.mit(*felder(a)) else vorgaben.ergaenzt(*felder(a))
        return basis.copy(
            standort = if (neuer) x.standort else basis.standort,
            bestaetigt = if (neuer) x.bestaetigt else basis.bestaetigt,
            vorgemerkt = if (neuer) x.vorgemerkt else basis.vorgemerkt,
            titel = waehle(a?.titel, basis.titel, x.gelesen.titel),
            autor = waehle(a?.autoren?.joinToString(", ")?.ifEmpty { null }, basis.autor, x.gelesen.autor),
            verlag = waehle(a?.verlag, basis.verlag, x.gelesen.verlag),
            sprache = waehle(a?.sprache, basis.sprache, x.gelesen.sprache),
            isbn = x.isbn_gescannt ?: if (vonHand) a?.isbn else a?.isbn ?: basis.isbn,
            entscheidung = x.entscheidung,
            status = x.status,
            paket = x.paket,
            angenommen = x.angenommen,
            zustand = x.zustand,
            signiert = x.signiert,
            widmung = x.widmung,
            rueckenBild = x.ruecken_bild ?: basis.rueckenBild,
            // Eine andere Ausgabe als die gemeldete heißt: Jemand hat schon gewählt oder berichtigt.
            korrigiert = basis.korrigiert || vonHand ||
                x.ausgabe != null && basis.ausgabe != null && x.ausgabe != basis.ausgabe.ausgabe,
            vorgaben = vorgaben.mit(
                "zustand" to x.zustand, "widmung" to x.widmung, "signiert" to jaNein(x.signiert),
            ).ergaenzt("isbn" to x.isbn_gescannt),
        )
    }

    private fun wende(
        buecher: MutableMap<String, Buch>,
        zeile: EreignisZeile,
        daten: JsonObject,
        fotos: Fotos,
    ) {
        fun aendere(exemplar: String?, neu: (Buch) -> Buch) {
            val buch = buecher[exemplar ?: return] ?: return
            buecher[exemplar] = neu(buch).copy(ausstehend = buch.ausstehend || zeile.zustand == Zustand.WARTET)
        }
        val exemplar = daten.text("exemplar")
        when (zeile.art) {
            "ausgabe_bestaetigt" -> aendere(exemplar) { bestaetige(it, daten.text("ausgabe")) }
            "angabe_korrigiert" -> aendere(exemplar) { korrigiere(it, daten).copy(korrigiert = true) }
            "isbn_gescannt" -> aendere(exemplar) {
                it.copy(isbn = daten.text("isbn"), vorgaben = it.vorgaben.mit("isbn" to daten.text("isbn")))
            }
            "freigegeben" -> daten["exemplare"]?.jsonArray?.forEach { eintrag ->
                val gesehen = eintrag.jsonObject
                aendere(gesehen.text("exemplar")) { buch ->
                    (gesehen.text("ausgabe")?.let { bestaetige(buch, it) } ?: buch).copy(umgestellt = null)
                }
            }
            "vorgemerkt" -> (exemplar?.let(::listOf) ?: imBild(buecher, fotos, daten.text("bild"))).forEach {
                aendere(it) { buch ->
                    val art = daten.text("art_des_werts")
                    buch.copy(vorgemerkt = true, entscheidung = null, gruende = buch.gruende + listOfNotNull(art))
                }
            }
            "entscheidung_besonders" -> aendere(exemplar) { entschieden(it, daten) }
            "status_geaendert" -> aendere(exemplar) { it.copy(status = daten.text("status")) }
            "standort_geaendert" -> aendere(exemplar) { buch ->
                val neu = daten["standort"]?.let { VertragJson.decodeFromJsonElement(Standort.serializer(), it) }
                buch.weggestellt(neu ?: buch.standort)
            }
            // Das alte Buch steht wieder am alten Platz; das zweite legt erst die Pipeline an.
            "doch_zwei_buecher" -> {
                val umstellung = daten.text("umstellung")
                buecher.values.firstOrNull { it.umgestellt?.umstellung == umstellung }?.let { alt ->
                    aendere(alt.exemplar) { it.weggestellt(it.umgestellt?.von ?: it.standort).copy(getrennt = true) }
                }
            }
            "ankauf_gemeldet" -> aendere(exemplar) {
                it.copy(angenommen = (daten["angenommen"] as? JsonPrimitive)?.booleanOrNull)
            }
            "paket_zugeordnet" -> aendere(exemplar) { it.copy(paket = daten.text("paket")) }
        }
    }

    /** Umstellfragen mit eigener, nicht abgelehnter Antwort: Es zählt die erste, gefragt wird nur einmal. */
    fun beantwortet(ereignisse: List<EreignisZeile>): Set<String> = geltende(ereignisse)
        .filter { it.first.art == "umstellung_geklaert" }
        .mapNotNullTo(mutableSetOf()) { it.second.text("frage") }

    /**
     * doch_verkaufen gilt nur für die genannten Arten. Deckt es nicht alle bekannten Gründe, bleibt
     * das Buch gesperrt und unentschieden; sind keine bekannt, lässt sich das nicht prüfen. Anders bei
     * einem schon entschiedenen Buch: Eine Freigabe ohne Arten bietet der Dialog erst an, wenn die Liste
     * der Besonderen keine Gründe nennt, dann hält nur noch die Entscheidung.
     */
    private fun entschieden(buch: Buch, daten: JsonObject): Buch {
        val entscheidung = daten.text("entscheidung")
        if (entscheidung != "doch_verkaufen") return buch.copy(entscheidung = entscheidung, vorgemerkt = true)
        val genannt = (daten["arten"] as? JsonArray)?.map { it.jsonPrimitive.content }.orEmpty().toSet()
        val gedeckt = buch.gruende.isNotEmpty() && genannt.containsAll(buch.gruende)
        val nurEntschieden = buch.entscheidung != null && buch.gruende.isEmpty() && genannt.isEmpty()
        return when {
            !buch.vorgemerkt -> buch.copy(entscheidung = entscheidung)
            gedeckt || nurEntschieden -> buch.copy(entscheidung = entscheidung, vorgemerkt = false)
            else -> buch.copy(entscheidung = null)
        }
    }

    /** Ein neuer Platz von Hand: Der Hinweis ist weg, der alte Platz bleibt für die Sperre gemerkt. */
    private fun Buch.weggestellt(neu: Standort) =
        copy(standort = neu, umgestellt = null, frueherePlaetze = frueherePlaetze + standort)

    /** Was die App über ihre Fotos und die offenen Umstellfragen weiß. */
    private class Fotos(
        val bilder: List<BildZeile>,
        val aufnahmen: List<AufnahmeZeile>,
        val eintraege: List<EintragZeile>,
    )

    /**
     * Die Bücher, die eine Vormerkung im Foto treffen kann. Näherung: Welcher Rücken an der Stelle steht,
     * weiß erst der Server. Bis dahin trifft sie die ganze Aufnahme und alles, was an deren Platz gemeint
     * sein kann: die Bücher, die dort stehen oder vor einer eigenen Eingabe dort standen (Umgestelltes
     * behält die Kennung seiner ersten Aufnahme), und die Kandidaten der Umstellfragen mit einer Sichtung
     * dort. Das sperrt eher zu viel. Ein Nachfoto zeigt nur sein Buch und meint keine Nachbarn.
     */
    private fun imBild(buecher: Map<String, Buch>, fotos: Fotos, bild: String?): List<String> {
        val aufnahme = fotos.bilder.firstOrNull { it.id == bild }?.aufnahme ?: return emptyList()
        val foto = fotos.aufnahmen.firstOrNull { it.id == aufnahme && it.exemplar == null }
            ?.let { lies(Standort.serializer(), it.standort) }
        val dort = buecher.values.filter { buch ->
            buch.aufnahme == aufnahme || (buch.frueherePlaetze + buch.standort).any { zeigt(foto, it) }
        }.map { it.exemplar }
        val gefragt = fotos.eintraege.filter { it.quelle == Quelle.RUECKMELDUNG && it.art == "umstellfrage" }
            .mapNotNull { lies(UmstellfrageMeldung.serializer(), it.daten) }
            .filter { zeigt(foto, it.standort) }
            .flatMap { frage -> frage.kandidaten.map { it.exemplar } }
        return (dort + gefragt).distinct()
    }

    /** Ein Foto zeigt einen Boden seines Kastens, ohne Angabe den ganzen. Ein Platz ohne Boden kann jeder sein. */
    private fun zeigt(foto: Standort?, platz: Standort): Boolean =
        foto != null && platz.kasten == foto.kasten &&
            (foto.boden == null || platz.boden == null || platz.boden == foto.boden)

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
        // Das Feld der nächsten Korrektur beginnt mit diesem Wert, Namen je Zeile.
        val zeilen = when {
            wert is JsonArray -> wert.joinToString("\n") { it.jsonPrimitive.content }
            feld == "signiert" -> jaNein((wert as? JsonPrimitive)?.booleanOrNull)
            else -> text
        }
        val buch = buch.copy(vorgaben = buch.vorgaben.mit(feld to zeilen))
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
        aufnahmen: List<AufnahmeZeile> = emptyList(),
        eintraege: List<EintragZeile> = emptyList(),
    ): Set<String> {
        val fotos = Fotos(bilder, aufnahmen, eintraege)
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
            if (exemplar != null) ohne += exemplar else ohne += imBild(buecher, fotos, daten.text("bild"))
        }
        return ohne
    }

    /**
     * Bücher mit einem abgeschlossenen Nachfoto, das der Server noch nicht verarbeitet hat; so lange
     * fehlen sie in ISBN-Listen, Vorschlägen und Paketen. Verarbeitet ist es, wenn er zu jedem Bild
     * „verarbeitet“ oder „fehlgeschlagen“ meldet. Dass sein Stand jünger ist, genügt nicht: Ein Foto
     * kann über Läufe warten. Ein Nachfoto, das er gar nicht nimmt, wartet auf den Menschen und
     * versteckt nichts.
     * Ausnahme ist ein Buch, das in seinem eigenen Nachfoto vorgemerkt wurde (markiert): Es fehlt ab
     * dem Vormerken, auch bei offener oder abgelehnter Aufnahme.
     */
    fun mitNachfotoUnterwegs(
        aufnahmen: List<AufnahmeZeile>,
        bilder: List<BildZeile>,
        eintraege: List<EintragZeile>,
        markiert: Set<String>,
    ): Set<String> {
        val gemeldet = eintraege.filter { it.quelle == Quelle.RUECKMELDUNG && it.art == "foto" }
            .mapNotNull { lies(FotoMeldung.serializer(), it.daten) }
            .filter { it.stand != "wartet" }
            .mapTo(mutableSetOf()) { it.bild }
        val offen = bilder.filter { it.id !in gemeldet }
        val unterwegs = offen.mapTo(mutableSetOf()) { it.aufnahme }
        val vorgemerkt = offen.filter { it.id in markiert }.mapTo(mutableSetOf()) { it.aufnahme }
        return aufnahmen
            .filter { it.id in if (it.abgeschlossen != null && !it.endgueltig) unterwegs else vorgemerkt }
            .mapNotNullTo(mutableSetOf()) { it.exemplar }
    }

    /**
     * Die Hindernisse, bei denen die App die Freigabe von sich aus anbietet. Nur genau die Texte des
     * Vertrags sind eines; jeder andere `hinweis` wird bloß angezeigt. Zurückgehaltene Bücher laufen
     * über ihre Gründe bei den besonderen.
     */
    fun hindernisse(vorschlaege: List<VerkaufsVorschlag>): List<VerkaufsVorschlag> = vorschlaege.filter {
        it.hinweis in Werte.HINDERNISSE && it.status in IM_VERKAUF && !it.zurueckgehalten
    }

    /** Eine eigene, nicht abgelehnte Freigabe genau dieses Bodens oder, ohne Boden, des ganzen Kastens. */
    fun freigegeben(ereignisse: List<EreignisZeile>, kasten: String, boden: String?): Boolean =
        geltende(ereignisse).any { (zeile, daten) ->
            zeile.art == "freigegeben" && daten.text("kasten") == kasten && daten.text("boden") == boden
        }

    /**
     * Die eigene Freigabe, die noch nicht verarbeitet ist (Verarbeitetes wird gelöscht), sofern sie
     * nicht verfallen ist, wie contracts/ unter „Verfall der Freigabe“ beschreibt. scanVorher: der Scan,
     * den der Server schon kennt. Ein neues Regalfoto, auf dem das Buch steht, erkennt erst der Server.
     * Das ist eine Näherung für die Anzeige: Ob die Freigabe gilt, entscheidet core/sperre.py.
     */
    fun offeneFreigabe(
        ereignisse: List<EreignisZeile>,
        aufnahmen: List<AufnahmeZeile>,
        exemplar: String,
        scanVorher: String?,
    ): EreignisZeile? {
        val eigene = geltende(ereignisse)
        val (zeile, daten) = eigene.lastOrNull {
            it.first.art == "entscheidung_besonders" && it.second.text("exemplar") == exemplar
        } ?: return null
        val seit = zeile.zeit.wand
        // Was der Server nie nimmt, ist keine Aufnahme des Buchs.
        val aufgenommen = aufnahmen.any { a ->
            a.exemplar == exemplar && !a.endgueltig && a.abgeschlossen?.let { it.wand >= seit } == true
        }
        return zeile.takeIf {
            daten.text("entscheidung") == "doch_verkaufen" && !aufgenommen &&
                !geaendert(eigene, exemplar, seit, scanVorher)
        }
    }

    /**
     * Nennt eine Eingabe ab `seit` etwas anderes als davor? Der erste Scan und die erste Ausgabe heben
     * nichts auf, eine erste Korrektur schon. Verglichen wird nur mit dem, was ein Mensch gesagt hat.
     */
    private fun geaendert(
        eigene: List<Pair<EreignisZeile, JsonObject>>,
        exemplar: String,
        seit: Long,
        scanVorher: String?,
    ): Boolean {
        val bisher = HashMap<String, JsonElement?>()
        if (scanVorher != null) bisher[SCAN] = JsonPrimitive(scanVorher)
        var geaendert = false
        for ((zeile, daten) in eigene) {
            for ((feld, wert) in angaben(zeile.art, daten, exemplar)) {
                val anders = if (feld in bisher) bisher[feld] != wert else feld != SCAN && feld != AUSGABE
                if (anders && zeile.zeit.wand >= seit) geaendert = true
                bisher[feld] = wert
            }
        }
        return geaendert
    }

    /** Was eine Eingabe über das Buch sagt, je Feld und Wert. */
    private fun angaben(art: String, daten: JsonObject, exemplar: String): List<Pair<String, JsonElement?>> {
        if (art == "freigegeben") {
            // Mit Ausgabe wirkt die Kastenfreigabe wie eine Bestätigung.
            return daten["exemplare"]?.jsonArray.orEmpty().map { it.jsonObject }
                .filter { it.text("exemplar") == exemplar && it.text("ausgabe") != null }
                .map { AUSGABE to it["ausgabe"] }
        }
        if (daten.text("exemplar") != exemplar) return emptyList()
        return when (art) {
            "angabe_korrigiert" -> listOf(daten.text("feld").orEmpty() to daten["wert"])
            "isbn_gescannt" -> listOf(SCAN to daten["isbn"])
            "ausgabe_bestaetigt" -> listOf(AUSGABE to daten["ausgabe"])
            else -> emptyList()
        }
    }

    /** Der jüngste eigene Titel zum Buch, der noch nicht verarbeitet ist. */
    fun offenerTitel(ereignisse: List<EreignisZeile>, exemplar: String): String? = geltende(ereignisse)
        .lastOrNull { (zeile, daten) ->
            zeile.art == "angabe_korrigiert" && daten.text("exemplar") == exemplar && daten.text("feld") == "titel"
        }
        ?.second?.text("wert")

    fun nichtInListen(ereignisse: List<EreignisZeile>): Set<String> = geltende(ereignisse)
        .filter { (zeile, daten) -> zeile.art == "angabe_korrigiert" && daten.text("feld") == "isbn" }
        .mapNotNull { it.second.text("exemplar") }
        .toSet()

    /** Einträge des Servers, die diese App nicht lesen kann. */
    fun unlesbare(eintraege: List<EintragZeile>): Int = eintraege.count { e ->
        val leser = when (e.quelle to e.art) {
            Quelle.RUECKMELDUNG to "foto" -> FotoMeldung.serializer()
            Quelle.RUECKMELDUNG to "boden" -> BodenMeldung.serializer()
            Quelle.RUECKMELDUNG to "kasten" -> KastenMeldung.serializer()
            Quelle.RUECKMELDUNG to "buch" -> BuchMeldung.serializer()
            Quelle.RUECKMELDUNG to "vormerkung" -> VormerkungsMeldung.serializer()
            Quelle.RUECKMELDUNG to "umstellfrage" -> UmstellfrageMeldung.serializer()
            Quelle.AENDERUNG to "ausgabe" -> Ausgabe.serializer()
            Quelle.AENDERUNG to "exemplar" -> Exemplar.serializer()
            // Eine Art, die diese App noch nicht kennt, ist kein Fehler.
            else -> null
        }
        e.daten == ABGEWIESEN || leser != null && lies(leser, e.daten) == null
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

/** Womit ein Buch in einer Sammlung mit diesem Zweck beginnt. */
fun anfangsstatus(zumAufloesen: Boolean): String = if (zumAufloesen) "offen" else "vorhanden"

/** Stände, die der Status-Dialog ausgraut: dieselbe Tabelle wie beim Server, damit niemand etwas wählt, das er ablehnt. */
fun gesperrteStatus(buch: Buch, zumAufloesen: Boolean): Set<String> = when {
    // Abgegeben nimmt nur ein Mensch zurück, und nur auf den Anfangsstatus des Zwecks.
    buch.status == "abgegeben" -> Werte.STATUS.toSet() - anfangsstatus(zumAufloesen)
    !buch.vorgemerkt -> emptySet()
    buch.entscheidung == null -> setOf("verkaufen", "spenden", "antiquariat", "abgegeben")
    else -> setOf("verkaufen")
}
