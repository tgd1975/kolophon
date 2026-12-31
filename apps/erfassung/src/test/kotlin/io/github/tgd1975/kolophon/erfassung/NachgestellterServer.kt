package io.github.tgd1975.kolophon.erfassung

import io.github.tgd1975.kolophon.api.Zeit
import io.github.tgd1975.kolophon.api.test.Vertrag
import io.github.tgd1975.kolophon.erfassung.daten.Dateien
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.JsonElement
import kotlinx.serialization.json.JsonNull
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.jsonArray
import kotlinx.serialization.json.jsonObject
import kotlinx.serialization.json.jsonPrimitive
import okhttp3.mockwebserver.Dispatcher
import okhttp3.mockwebserver.MockResponse
import okhttp3.mockwebserver.MockWebServer
import okhttp3.mockwebserver.RecordedRequest
import okhttp3.mockwebserver.SocketPolicy
import okio.Buffer
import java.io.File
import java.net.InetAddress
import java.time.Instant
import java.time.ZoneOffset
import java.time.format.DateTimeFormatter

/**
 * Ein kleiner Server, der sich wie der Vertrag verhält: Er prüft jeden Körper gegen die Schemas,
 * merkt sich Aufnahmen und Ereignisse und lässt sich stören.
 */
class NachgestellterServer {
    class Aufnahme(val anlegen: JsonObject) {
        val bilder = LinkedHashMap<String, String>()
        var abschluss: JsonObject? = null
    }

    enum class Stoerung {
        /** Verbindung bricht, bevor der Server etwas tut. */
        VERBINDUNG_WEG,

        /** Der Server speichert, aber die Antwort geht verloren. */
        ANTWORT_VERLOREN,
    }

    val server = MockWebServer()
    val schluessel = "nur-im-test"
    var sammlung = "probe-a"
    var jetzt = 1_800_000_000_000L
    var datenbestand = "00000000-0000-4000-8000-0000000000d1"
    var stand: Long? = 1_700_000_000_000L
    var jsonBytes = 1_000_000L
    var netzAus = false
    var faehigkeiten = listOf("captures", "results", "changes", "events", "images", "verkauf")

    val aufnahmen = LinkedHashMap<String, Aufnahme>()
    val ereignisse = LinkedHashMap<String, JsonObject>()
    val rueckmeldungen = mutableListOf<JsonObject>()
    val aenderungen = mutableListOf<JsonObject>()
    var listen = """{"stand":null,"listen":[]}"""
    var vorschlaege = """{"stand":null,"eintraege":[],"weiter":null}"""
    var besondere = """{"stand":null,"buecher":[]}"""

    /** Bilder nach Prüfsumme. */
    val bilder = HashMap<String, ByteArray>()
    val anfragen = mutableListOf<String>()
    val verstoesse = mutableListOf<String>()
    var stapel = mutableListOf<Int>()

    /** Ablehnung je Ereignisart, etwa vorgemerkt. */
    val ablehnen = HashMap<String, String>()

    /** Liefert für eine Anfrage "METHODE /pfad" eine Antwort anstelle der richtigen. */
    var stoerung: (String) -> Any? = { null }

    val adresse get() = "http://127.0.0.1:${server.port}"

    fun starte() {
        server.dispatcher = object : Dispatcher() {
            override fun dispatch(request: RecordedRequest): MockResponse = synchronized(this@NachgestellterServer) {
                beantworte(request)
            }
        }
        server.start(InetAddress.getByName("127.0.0.1"), 0)
    }

    fun stoppe() = server.shutdown()

    private fun beantworte(r: RecordedRequest): MockResponse {
        val aufruf = "${r.method} ${r.path!!.substringBefore('?')}"
        if (netzAus) return MockResponse().setSocketPolicy(SocketPolicy.DISCONNECT_AFTER_REQUEST)
        val gestoert = stoerung(aufruf)
        if (gestoert == Stoerung.VERBINDUNG_WEG) {
            return MockResponse().setSocketPolicy(SocketPolicy.DISCONNECT_AFTER_REQUEST)
        }
        if (gestoert is MockResponse) return gestoert.setHeader("Date", datum())
        anfragen += aufruf
        val antwort = antworte(r, aufruf)
        if (gestoert == Stoerung.ANTWORT_VERLOREN) {
            return MockResponse().setSocketPolicy(SocketPolicy.DISCONNECT_AFTER_REQUEST)
        }
        return antwort.setHeader("Date", datum())
    }

    private fun datum() = DateTimeFormatter.RFC_1123_DATE_TIME.format(Instant.ofEpochMilli(jetzt).atZone(ZoneOffset.UTC))

    private fun json(status: Int, koerper: JsonElement) =
        MockResponse().setResponseCode(status).setHeader("Content-Type", "application/json").setBody(koerper.toString())

    private fun roh(status: Int, koerper: String) =
        MockResponse().setResponseCode(status).setHeader("Content-Type", "application/json").setBody(koerper)

    fun fehler(status: Int, code: String, fehlende: List<String>? = null): MockResponse {
        val details = fehlende?.let { JsonObject(mapOf("fehlende" to JsonArray(it.map(::JsonPrimitive)))) } ?: JsonNull
        val inhalt = mapOf("code" to JsonPrimitive(code), "meldung" to JsonPrimitive("Fester Text."), "details" to details)
        val koerper = JsonObject(mapOf("fehler" to JsonObject(inhalt)))
        geprueft("api/Fehler", koerper.toString())
        return json(status, koerper)
    }

    private fun geprueft(schema: String, koerper: String): JsonElement? {
        val fehler = Vertrag.fehler(schema, koerper)
        if (fehler.isNotEmpty()) verstoesse += "$schema: $fehler"
        return if (fehler.isEmpty()) Json.parseToJsonElement(koerper) else null
    }

    private fun JsonObject.text(name: String) = get(name)!!.jsonPrimitive.content

    private fun zuSpaet(zeit: String) = Zeit.millis(zeit) > jetzt + 5 * 60_000

    private fun antworte(r: RecordedRequest, aufruf: String): MockResponse {
        if (r.getHeader("X-Kolophon-Geraet") != schluessel) return fehler(401, "nicht_angemeldet")
        val teile = r.path!!.substringBefore('?').split('/').drop(2)
        val since = r.requestUrl!!.queryParameter("since")?.toLong() ?: 0
        val limit = r.requestUrl!!.queryParameter("limit")?.toInt() ?: 100
        return when {
            aufruf == "GET /v1/info" -> info()
            aufruf == "POST /v1/captures" -> anlegen(r)
            r.method == "PUT" && teile.getOrNull(2) == "bilder" -> bild(r, teile[1], teile[3])
            r.method == "POST" && teile.getOrNull(2) == "abschluss" -> abschluss(r, teile[1])
            r.method == "GET" && teile[0] == "captures" ->
                aufnahmen[teile[1]]?.let { json(200, standVon(teile[1], it)) } ?: fehler(404, "nicht_gefunden")
            aufruf == "POST /v1/events" -> events(r)
            aufruf == "GET /v1/results" -> seite(rueckmeldungen, since, limit, "api/Rueckmeldungen")
            aufruf == "GET /v1/changes" -> seite(aenderungen, since, limit, "api/Aenderungen")
            aufruf == "GET /v1/verkauf/listen" -> roh(200, listen.also { geprueft("api/IsbnListen", it) })
            aufruf == "GET /v1/verkauf/vorschlaege" ->
                roh(200, vorschlaege.also { geprueft("api/VerkaufsVorschlaege", it) })
            aufruf == "GET /v1/verkauf/besondere" -> roh(200, besondere.also { geprueft("api/Besondere", it) })
            r.method == "GET" && teile[0] == "images" ->
                bilder[teile[1]]?.let {
                    MockResponse().setHeader("Content-Type", "image/jpeg").setBody(Buffer().write(it))
                } ?: fehler(404, "nicht_gefunden")
            else -> fehler(404, "nicht_gefunden")
        }
    }

    private fun info(): MockResponse {
        val letzte = { liste: List<JsonObject> -> liste.maxOfOrNull { it.text("nummer").toLong() } ?: 0 }
        val standText = stand?.let { "\"${Zeit.text(it)}\"" } ?: "null"
        val koerper = """{"backend":"lokal","version":"0.1.0","api":"v1","mindestversion_app":"0.1.0",
            "faehigkeiten":[${faehigkeiten.joinToString(",") { "\"$it\"" }}],
            "sammlung":{"kennung":"$sammlung","name":"Probesammlung","zweck":"aufloesen"},
            "stand":$standText,"datenbestand":"$datenbestand",
            "letzte_aenderung":${letzte(aenderungen)},"letzte_rueckmeldung":${letzte(rueckmeldungen)},
            "grenzen":{"bild_bytes":5000000,"bild_pixel":16000000,"bilder_je_aufnahme":200,"json_bytes":$jsonBytes}}"""
        geprueft("api/Info", koerper)
        return roh(200, koerper)
    }

    private fun standVon(id: String, a: Aufnahme) = JsonObject(
        mapOf(
            "aufnahme" to JsonPrimitive(id),
            "art" to a.anlegen.getValue("art"),
            "stand" to JsonPrimitive(if (a.abschluss == null) "offen" else "abgeschlossen"),
            "bilder" to JsonArray(a.bilder.keys.map(::JsonPrimitive)),
        ),
    )

    private fun anlegen(r: RecordedRequest): MockResponse {
        val koerper = geprueft("api/AufnahmeAnlegen", r.body.clone().readUtf8())?.jsonObject
            ?: return fehler(422, "anfrage_ungueltig")
        val id = koerper.text("aufnahme")
        if (koerper.text("sammlung") != sammlung) return fehler(404, "nicht_gefunden")
        aufnahmen[id]?.let {
            return if (it.anlegen == koerper) json(200, standVon(id, it)) else fehler(409, "konflikt")
        }
        if (zuSpaet(koerper.text("begonnen"))) return fehler(422, "zeit_falsch")
        val neu = Aufnahme(koerper)
        aufnahmen[id] = neu
        return json(201, standVon(id, neu))
    }

    private fun bild(r: RecordedRequest, aufnahme: String, bild: String): MockResponse {
        val a = aufnahmen[aufnahme] ?: return fehler(404, "nicht_gefunden")
        val bytes = r.body.clone().readByteArray()
        val summe = Dateien.sha256(bytes)
        if (r.getHeader("X-Kolophon-SHA256") != summe) return fehler(422, "pruefsumme_falsch")
        if (String(bytes, Charsets.ISO_8859_1).contains("Exif")) return fehler(422, "ortsdaten_enthalten")
        val vorher = a.bilder.put(bild, summe)
        if (vorher != null && vorher != summe) return fehler(409, "konflikt")
        val koerper = """{"bild":"$bild","sha256":"$summe"}"""
        geprueft("api/BildStand", koerper)
        return roh(if (vorher == null) 201 else 200, koerper)
    }

    private fun abschluss(r: RecordedRequest, aufnahme: String): MockResponse {
        val roh = r.body.clone().readUtf8()
        val gelesen = Json.parseToJsonElement(roh).jsonObject
        geprueft("api/AufnahmeAbschluss", if (kenntBoden) roh else ohneBoden(gelesen).toString())
            ?: return fehler(422, "anfrage_ungueltig")
        val koerper = gelesen
        val a = aufnahmen[aufnahme] ?: return fehler(404, "nicht_gefunden")
        val bilder = koerper.getValue("bilder").jsonArray.map { it.jsonObject }
        if (koerper.text("anzahl").toInt() != bilder.size) return fehler(422, "anfrage_ungueltig")
        a.abschluss?.let { return if (it == koerper) json(200, standVon(aufnahme, a)) else fehler(409, "konflikt") }
        val zeiten = bilder.map { it.text("aufgenommen") } + koerper.text("abgeschlossen")
        if (zeiten.any(::zuSpaet)) return fehler(422, "zeit_falsch")
        val fehlende = bilder.filter { a.bilder[it.text("bild")] != it.text("sha256") }.map { it.text("bild") }
        if (fehlende.isNotEmpty()) return fehler(409, "unvollstaendig", fehlende)
        a.abschluss = koerper
        return json(200, standVon(aufnahme, a))
    }

    // Bis der Vertrag `naechster_boden` kennt (Zweig pipeline), prüft das Schema den Körper ohne das Feld;
    // danach von selbst mit.
    private val kenntBoden = "naechster_boden" in File(Vertrag.wurzel, "api/schema.json").readText()

    private fun ohneBoden(abschluss: JsonObject): JsonObject {
        val bilder = abschluss.getValue("bilder").jsonArray.map { JsonObject(it.jsonObject - "naechster_boden") }
        return JsonObject(abschluss + ("bilder" to JsonArray(bilder)))
    }

    private fun events(r: RecordedRequest): MockResponse {
        val roh = r.body.clone().readUtf8()
        if (roh.toByteArray().size > jsonBytes) return fehler(413, "zu_gross")
        val koerper = geprueft("api/EreignisStapel", roh)?.jsonObject ?: return fehler(422, "anfrage_ungueltig")
        val liste = koerper.getValue("ereignisse").jsonArray.map { it.jsonObject }
        stapel += liste.size
        val ergebnisse = liste.mapIndexed { stelle, e ->
            val gueltig = geprueft("ereignisse/ereignis", e.toString()) != null
            val kennung = e.text("kennung")
            val grund = when {
                !gueltig -> "schema"
                e.text("sammlung") != sammlung -> "sammlung_falsch"
                kennung in ereignisse -> if (ereignisse[kennung] == e) null else "inhalt_abweichend"
                zuSpaet(e.text("zeitpunkt")) -> "zeit_falsch"
                else -> ablehnen[e.text("art")]
            }
            val ergebnis = when {
                grund != null -> "abgelehnt"
                kennung in ereignisse -> "bekannt"
                else -> "angenommen".also { ereignisse[kennung] = e }
            }
            JsonObject(
                mapOf(
                    "stelle" to JsonPrimitive(stelle),
                    "kennung" to JsonPrimitive(kennung),
                    "ergebnis" to JsonPrimitive(ergebnis),
                    "grund" to (grund?.let(::JsonPrimitive) ?: JsonNull),
                    "meldung" to (grund?.let { JsonPrimitive("Fester Text.") } ?: JsonNull),
                ),
            )
        }
        val antwort = JsonObject(mapOf("ergebnisse" to JsonArray(ergebnisse)))
        geprueft("api/EreignisAntwort", antwort.toString())
        return json(200, antwort)
    }

    private fun seite(liste: List<JsonObject>, since: Long, limit: Int, schema: String): MockResponse {
        val neuer = liste.filter { it.text("nummer").toLong() > since }.sortedBy { it.text("nummer").toLong() }
        val teil = neuer.take(minOf(limit, seitengroesse))
        val antwort = JsonObject(
            mapOf(
                "eintraege" to JsonArray(teil),
                "naechste" to JsonPrimitive(teil.lastOrNull()?.text("nummer")?.toLong() ?: since),
                "weitere" to JsonPrimitive(teil.size < neuer.size),
            ),
        )
        geprueft(schema, antwort.toString())
        return json(200, antwort)
    }

    var seitengroesse = 500
}
