package io.github.tgd1975.kolophon.api

import kotlinx.serialization.KSerializer
import kotlinx.serialization.SerializationException
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.JsonObject
import java.io.ByteArrayOutputStream
import java.io.File
import java.io.IOException
import java.io.InputStream
import java.net.HttpURLConnection
import java.net.Proxy
import java.net.URI
import java.net.URLEncoder
import java.time.ZonedDateTime
import java.time.format.DateTimeFormatter

/** Ergebnis eines Aufrufs. serverZeit ist der Date-Kopf, gemessen an der Uhr des Servers. */
sealed interface Antwort<out T> {
    data class Erfolg<T>(val wert: T, val serverZeit: Long?) : Antwort<T>

    /** Der Server hat geantwortet, aber nicht mit Erfolg. code ist null ohne Körper nach Vertrag. */
    data class Abgelehnt(
        val status: Int,
        val code: String?,
        val meldung: String?,
        val details: FehlerDetails?,
        val serverZeit: Long?,
    ) : Antwort<Nothing>

    data object KeinNetz : Antwort<Nothing>
}

val VertragJson = Json {
    ignoreUnknownKeys = true
    explicitNulls = false
    encodeDefaults = false
}

/**
 * Die Aufrufe des Vertrags. Umleitungen werden nie verfolgt, damit der Geräteschlüssel nur an die
 * eingestellte Adresse geht. Nichts wird protokolliert. Alle Aufrufe blockieren.
 */
class ApiKlient(
    private val adresse: Serveradresse,
    private val schluessel: String,
    private val zeitlimitMs: Int = 30_000,
) {
    fun info(): Antwort<Info> = hole("/v1/info", Info.serializer())

    fun aufnahmeAnlegen(koerper: AufnahmeAnlegen): Antwort<AufnahmeStand> =
        sende("/v1/captures", AufnahmeStand.serializer(), VertragJson.encodeToString(AufnahmeAnlegen.serializer(), koerper))

    fun aufnahmeStand(aufnahme: String): Antwort<AufnahmeStand> =
        hole("/v1/captures/$aufnahme", AufnahmeStand.serializer())

    fun bildHochladen(aufnahme: String, bild: String, datei: File, sha256: String): Antwort<BildStand> =
        aufruf("PUT", "/v1/captures/$aufnahme/bilder/$bild", BildStand.serializer()) { verbindung ->
            verbindung.doOutput = true
            verbindung.setRequestProperty("Content-Type", "image/jpeg")
            verbindung.setRequestProperty("X-Kolophon-SHA256", sha256)
            verbindung.setFixedLengthStreamingMode(datei.length())
            verbindung.outputStream.use { aus -> datei.inputStream().use { it.copyTo(aus) } }
        }

    fun aufnahmeAbschliessen(aufnahme: String, koerper: AufnahmeAbschluss): Antwort<AufnahmeStand> = sende(
        "/v1/captures/$aufnahme/abschluss",
        AufnahmeStand.serializer(),
        VertragJson.encodeToString(AufnahmeAbschluss.serializer(), koerper),
    )

    fun rueckmeldungen(since: Long, limit: Int = 200): Antwort<Rueckmeldungen> =
        hole("/v1/results?since=$since&limit=$limit", Rueckmeldungen.serializer())

    fun aenderungen(since: Long, limit: Int = 200): Antwort<Aenderungen> =
        hole("/v1/changes?since=$since&limit=$limit", Aenderungen.serializer())

    fun ereignisse(ereignisse: List<Ereignis>): Antwort<EreignisAntwort> =
        sende("/v1/events", EreignisAntwort.serializer(), stapel(ereignisse))

    fun bild(hash: String, groesse: String): Antwort<ByteArray> {
        val hoechstens = if (groesse == "klein") BILD_KLEIN_MAX else BILD_MAX
        return rufe("GET", "/v1/images/$hash?groesse=$groesse", {}) { it.lies(hoechstens) }
    }

    fun vorschlaege(ab: String?): Antwort<VerkaufsVorschlaege> {
        val seite = ab?.let { "?limit=500&ab=${URLEncoder.encode(it, "UTF-8")}" } ?: "?limit=500"
        return hole("/v1/verkauf/vorschlaege$seite", VerkaufsVorschlaege.serializer())
    }

    fun isbnListen(): Antwort<IsbnListen> = hole("/v1/verkauf/listen", IsbnListen.serializer())

    fun besondere(): Antwort<Besondere> = hole("/v1/verkauf/besondere", Besondere.serializer())

    private fun <T> hole(pfad: String, leser: KSerializer<T>): Antwort<T> = aufruf("GET", pfad, leser) {}

    private fun <T> sende(pfad: String, leser: KSerializer<T>, koerper: String): Antwort<T> =
        aufruf("POST", pfad, leser) { verbindung ->
            val bytes = koerper.toByteArray()
            verbindung.doOutput = true
            verbindung.setRequestProperty("Content-Type", "application/json")
            verbindung.setFixedLengthStreamingMode(bytes.size)
            verbindung.outputStream.use { it.write(bytes) }
        }

    private fun <T> aufruf(
        methode: String,
        pfad: String,
        leser: KSerializer<T>,
        fuelle: (HttpURLConnection) -> Unit,
    ): Antwort<T> = rufe(methode, pfad, fuelle) {
        VertragJson.decodeFromString(leser, it.lies(JSON_MAX).decodeToString())
    }

    private fun <T> rufe(
        methode: String,
        pfad: String,
        fuelle: (HttpURLConnection) -> Unit,
        lese: (InputStream) -> T,
    ): Antwort<T> {
        var verbindung: HttpURLConnection? = null
        try {
            val url = URI(adresse.text + pfad).toURL()
            // 127.0.0.1 ist das Kabel zum Rechner: nie über einen eingestellten Proxy.
            verbindung = (if (adresse.ueberUsb) url.openConnection(Proxy.NO_PROXY) else url.openConnection())
                as HttpURLConnection
            verbindung.instanceFollowRedirects = false
            verbindung.useCaches = false
            verbindung.connectTimeout = zeitlimitMs
            verbindung.readTimeout = zeitlimitMs
            verbindung.requestMethod = methode
            verbindung.setRequestProperty("X-Kolophon-Geraet", schluessel)
            fuelle(verbindung)
            val status = verbindung.responseCode
            val zeit = serverZeit(verbindung.getHeaderField("Date"))
            if (status !in 200..299) return abgelehnt(status, verbindung.errorStream, zeit)
            return try {
                Antwort.Erfolg(verbindung.inputStream.use(lese), zeit)
            } catch (_: ZuGross) {
                // Ein eigener Fall: Das ist kein Netzausfall, der Rest soll weitergehen.
                Antwort.Abgelehnt(status, "zu_gross", null, null, zeit)
            } catch (_: SerializationException) {
                Antwort.Abgelehnt(status, null, null, null, zeit)
            } catch (_: IllegalArgumentException) {
                Antwort.Abgelehnt(status, null, null, null, zeit)
            } catch (_: StackOverflowError) {
                // Zu tief geschachtelt: unlesbar wie jede andere Antwort, die nicht passt.
                Antwort.Abgelehnt(status, null, null, null, zeit)
            }
        } catch (_: IOException) {
            return Antwort.KeinNetz
        } finally {
            verbindung?.disconnect()
        }
    }

    private fun abgelehnt(status: Int, strom: InputStream?, zeit: Long?): Antwort.Abgelehnt {
        val fehler = try {
            strom?.use { VertragJson.decodeFromString(Fehler.serializer(), it.lies(JSON_MAX).decodeToString()) }
        } catch (_: IOException) {
            null
        } catch (_: IllegalArgumentException) {
            // SerializationException gehört dazu: kein Körper nach Vertrag.
            null
        } catch (_: StackOverflowError) {
            null
        }
        return Antwort.Abgelehnt(status, fehler?.fehler?.code, fehler?.fehler?.meldung, fehler?.fehler?.details, zeit)
    }

    private fun InputStream.lies(hoechstens: Int): ByteArray {
        val aus = ByteArrayOutputStream()
        val block = ByteArray(16 * 1024)
        while (true) {
            val n = read(block)
            if (n < 0) return aus.toByteArray()
            if (aus.size() + n > hoechstens) throw ZuGross()
            aus.write(block, 0, n)
        }
    }

    private class ZuGross : IOException("Antwort zu groß")

    private fun serverZeit(kopf: String?): Long? = kopf?.let {
        runCatching { ZonedDateTime.parse(it, DateTimeFormatter.RFC_1123_DATE_TIME).toInstant().toEpochMilli() }
            .getOrNull()
    }

    companion object {
        private const val JSON_MAX = 32 * 1024 * 1024
        private const val BILD_MAX = 48 * 1024 * 1024
        private const val BILD_KLEIN_MAX = 4 * 1024 * 1024

        /** Körper von POST /v1/events. Auch für die Größe eines Stapels. */
        fun stapel(ereignisse: List<Ereignis>): String = JsonObject(
            mapOf(
                "ereignisse" to
                    JsonArray(ereignisse.map { VertragJson.encodeToJsonElement(Ereignis.serializer(), it) }),
            ),
        ).toString()
    }
}
