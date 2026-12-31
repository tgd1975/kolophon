package io.github.tgd1975.kolophon.api

import io.github.tgd1975.kolophon.api.test.Vertrag
import okhttp3.mockwebserver.MockResponse
import okhttp3.mockwebserver.MockWebServer
import okhttp3.mockwebserver.SocketPolicy
import okio.Buffer
import org.junit.After
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Before
import org.junit.Rule
import org.junit.Test
import org.junit.rules.TemporaryFolder
import java.io.IOException
import java.net.InetSocketAddress
import java.net.Proxy
import java.net.ProxySelector
import java.net.SocketAddress
import java.net.URI

class ApiKlientTest {
    @get:Rule val ordner = TemporaryFolder()
    private val server = MockWebServer()
    private val geheim = "nur-im-test"

    @Before fun starte() = server.start(java.net.InetAddress.getByName("127.0.0.1"), 0)

    @After fun stoppe() = server.shutdown()

    private fun klient(pfad: String = "") =
        ApiKlient(Serveradresse.lese("http://127.0.0.1:${server.port}$pfad")!!, geheim, zeitlimitMs = 2_000)

    private fun json(status: Int, koerper: String) =
        MockResponse().setResponseCode(status).setHeader("Content-Type", "application/json").setBody(koerper)

    @Test
    fun schluesselImEigenenKopfUndServerzeit() {
        server.enqueue(
            json(200, Vertrag.beispiel("api/Info.json")).setHeader("Date", "Thu, 01 Jan 1970 00:00:05 GMT"),
        )
        val antwort = klient("/api").info() as Antwort.Erfolg
        assertEquals(5_000L, antwort.serverZeit)
        val anfrage = server.takeRequest()
        assertEquals("/api/v1/info", anfrage.path)
        assertEquals(geheim, anfrage.getHeader("X-Kolophon-Geraet"))
        assertNull(anfrage.getHeader("Authorization"))
    }

    @Test
    fun bildMitPruefsummeUndTyp() {
        val datei = ordner.newFile("bild").apply { writeBytes(byteArrayOf(-1, -40, -1, -39)) }
        server.enqueue(json(201, Vertrag.beispiel("api/BildStand.json")))
        klient().bildHochladen("a1", "b1", datei, "f".repeat(64))
        val anfrage = server.takeRequest()
        assertEquals("PUT", anfrage.method)
        assertEquals("/v1/captures/a1/bilder/b1", anfrage.path)
        assertEquals("f".repeat(64), anfrage.getHeader("X-Kolophon-SHA256"))
        assertEquals("image/jpeg", anfrage.getHeader("Content-Type"))
        assertEquals(4L, anfrage.bodySize)
    }

    @Test
    fun fehlerNachVertragUndOhne() {
        server.enqueue(json(409, Vertrag.beispiel("api/Fehler.json")))
        server.enqueue(MockResponse().setResponseCode(404).setBody("<html>nicht da</html>"))
        val erste = klient().info() as Antwort.Abgelehnt
        assertEquals(409, erste.status)
        assertTrue(erste.code != null)
        val zweite = klient().info() as Antwort.Abgelehnt
        assertNull(zweite.code)
    }

    @Test
    fun abbruchUndUnlesbareAntwortSindKeinErfolg() {
        // HttpURLConnection fragt bei GET von sich aus ein zweites Mal.
        repeat(2) { server.enqueue(MockResponse().setSocketPolicy(SocketPolicy.DISCONNECT_AFTER_REQUEST)) }
        assertEquals(Antwort.KeinNetz, klient().info())
        server.enqueue(json(200, "{halb"))
        assertTrue(klient().info() is Antwort.Abgelehnt)
    }

    /** R2: Sehr tiefe Verschachtelung ist eine unlesbare Antwort, kein Absturz. */
    @Test
    fun zuTiefVerschachteltIstUnlesbar() {
        val tief = """{"a":""" + "[".repeat(200_000) + "]".repeat(200_000) + "}"
        server.enqueue(
            json(
                200,
                """{"eintraege":[{"nummer":1,"art":"buch","kennung":"k","zeitpunkt":"2027-01-01T00:00:00Z",
                "geloescht":false,"daten":$tief}],"naechste":1,"weitere":false}""",
            ),
        )
        val antwort = klient().rueckmeldungen(0) as Antwort.Abgelehnt
        assertEquals(200, antwort.status)
        assertNull(antwort.code)
    }

    @Test
    fun umleitungenWerdenNichtVerfolgt() {
        val fremd = MockWebServer().apply { start(java.net.InetAddress.getByName("127.0.0.1"), 0) }
        try {
            server.enqueue(MockResponse().setResponseCode(302).setHeader("Location", fremd.url("/v1/info")))
            val antwort = klient().info() as Antwort.Abgelehnt
            assertEquals(302, antwort.status)
            assertEquals("der Schlüssel darf nie woanders ankommen", 0, fremd.requestCount)
        } finally {
            fremd.shutdown()
        }
    }

    @Test
    fun ereignisseAlsStapel() {
        server.enqueue(json(200, Vertrag.beispiel("api/EreignisAntwort.json")))
        val eingabe = Eingabe.StatusGeaendert("00000000-0000-4000-8000-000000000001", "entnommen")
        klient().ereignisse(
            listOf(
                Ereignis(
                    "00000000-0000-4000-8000-000000000010", "00000000-0000-4000-8000-000000000011",
                    Zeit.text(1_000), "probe-a", eingabe.art, eingabe.daten(),
                ),
            ),
        )
        val koerper = server.takeRequest().body.readUtf8()
        assertEquals(emptyList<String>(), Vertrag.fehler("api/EreignisStapel", koerper))
    }

    /** 127.0.0.1 ist das Kabel: Ein eingestellter Proxy darf den Schlüssel nie sehen. */
    @Test
    fun ueberUsbGehtNichtsUeberEinenProxy() {
        val vorher = ProxySelector.getDefault()
        ProxySelector.setDefault(object : ProxySelector() {
            override fun select(uri: URI) =
                listOf(Proxy(Proxy.Type.HTTP, InetSocketAddress.createUnresolved("127.0.0.1", 1)))

            override fun connectFailed(uri: URI, sa: SocketAddress, ioe: IOException) = Unit
        })
        try {
            server.enqueue(json(200, Vertrag.beispiel("api/Info.json")))
            assertTrue(klient().info() is Antwort.Erfolg)
        } finally {
            ProxySelector.setDefault(vorher)
        }
    }

    @Test
    fun einUebergrossesKleinesBildWirdAbgewiesenUndIstKeinNetzausfall() {
        server.enqueue(MockResponse().setBody(Buffer().write(ByteArray(5 * 1024 * 1024))))
        val antwort = klient().bild("a".repeat(64), "klein")
        assertEquals("zu_gross", (antwort as Antwort.Abgelehnt).code)
    }
}
