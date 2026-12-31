package io.github.tgd1975.kolophon.erfassung

import android.content.Context
import android.content.SharedPreferences
import androidx.test.core.app.ApplicationProvider
import io.github.tgd1975.kolophon.api.Antwort
import io.github.tgd1975.kolophon.api.Grenzen
import io.github.tgd1975.kolophon.api.Info
import io.github.tgd1975.kolophon.api.Sammlung
import io.github.tgd1975.kolophon.api.Serveradresse
import io.github.tgd1975.kolophon.api.Standort
import io.github.tgd1975.kolophon.erfassung.daten.Datenbank
import io.github.tgd1975.kolophon.erfassung.daten.Einstellungen
import io.github.tgd1975.kolophon.erfassung.daten.Tresor
import io.github.tgd1975.kolophon.erfassung.fach.Verbunden
import io.github.tgd1975.kolophon.erfassung.fach.verbinde
import kotlinx.coroutines.runBlocking
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Assert.assertThrows
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.RobolectricTestRunner
import javax.crypto.KeyGenerator

@RunWith(RobolectricTestRunner::class)
class VerbindenTest {
    private val context: Context = ApplicationProvider.getApplicationContext()
    private val werte = context.getSharedPreferences("test", Context.MODE_PRIVATE)
    private val aes = KeyGenerator.getInstance("AES").apply { init(256) }.generateKey()
    private val tresor = Tresor { aes }
    private val e = Einstellungen(werte, tresor)
    private val gefragt = mutableListOf<Pair<String, String>>()

    private val usb = "http://127.0.0.1:8000"
    private val anderswo = "https://anderswo.example"

    private fun info(kennung: String) = Info(
        "lokal", "0.1.0", "v1", "0.1.0", listOf("captures"), Sammlung(kennung, "Probe", "aufloesen"), null,
        "00000000-0000-4000-8000-0000000000d1", 0, 0, Grenzen(5_000_000, 16_000_000, 200, 1_000_000),
    )

    private val gemerkt = mutableListOf<Info>()

    private fun verbinde(adresse: String, schluessel: String, kennung: String = "probe-a") = runBlocking {
        verbinde(e, adresse, schluessel, merke = { gemerkt += it }) { a, s ->
            gefragt += a.text to s
            Antwort.Erfolg(info(kennung), null)
        }
    }

    /** A11: Die Grenzen liegen schon am Handy, bevor das erste Foto verarbeitet wird. */
    @Test
    fun beimVerbindenWirdDieAuskunftGemerkt() {
        verbinde(usb, "nur-im-test", "../x")
        assertEquals(emptyList<Info>(), gemerkt)
        verbinde(usb, "nur-im-test")
        assertEquals(listOf(info("probe-a")), gemerkt)
    }

    @Test
    fun eineKennungDieKeineIstWirdNieGespeichert() {
        for (kennung in listOf("../x", "a/b", "", "A", "x".repeat(41))) {
            assertEquals(kennung, Verbunden.Nein("antwort_unlesbar"), verbinde(usb, "nur-im-test", kennung))
            assertNull(kennung, e.sammlung)
            assertNull("auch kein Schlüssel", e.schluessel())
        }
    }

    @Test
    fun ausEinerKennungWirdNieEinPfadNachOben() {
        for (kennung in listOf("../x", "a/b", "")) {
            assertThrows(IllegalArgumentException::class.java) { Datenbank.dateiname(kennung) }
            assertThrows(IllegalArgumentException::class.java) { Behaelter(context).dateien(kennung) }
        }
    }

    @Test
    fun neueAdresseMitLeeremSchluesselfeldSchicktNichts() {
        verbinde(usb, "nur-im-test")
        gefragt.clear()
        assertEquals(Verbunden.Nein("schluessel_fehlt"), verbinde(anderswo, ""))
        assertEquals(emptyList<Pair<String, String>>(), gefragt)
        assertNull("der alte Schlüssel ist gelöscht", e.schluessel())
    }

    @Test
    fun gleicheAdresseMitLeeremFeldNimmtDenGespeichertenSchluessel() {
        verbinde(usb, "nur-im-test")
        gefragt.clear()
        verbinde(usb, "")
        assertEquals(listOf(usb to "nur-im-test"), gefragt)
    }

    /** Ändert sich die Adresse zwischen zwei Lesungen, darf der neue Schlüssel nicht an die alte gehen. */
    @Test
    fun adresseUndSchluesselStammenAusDerselbenLesung() {
        val neu = Serveradresse.lese(anderswo)!!
        Einstellungen(werte, tresor).verbinde(neu, "schluessel-der-neuen", info("probe-a").sammlung)
        var gelesen = 0
        val wechselnd = object : SharedPreferences by werte {
            override fun getString(key: String?, defValue: String?) =
                if (key == "adresse" && gelesen++ == 0) usb else werte.getString(key, defValue)
        }
        val zugang = Einstellungen(wechselnd, tresor).zugang()
        assertNull(zugang?.let { (adresse, schluessel) -> "${adresse.text} $schluessel" })
    }

    /** T12: Nach dem Wechsel der Sammlung bleibt Wartendes liegen und geht erst beim Zurückwechseln. */
    @Test
    fun wechselDerSammlungLaesstWartendesLiegen() {
        val server = NachgestellterServer().apply { starte() }
        try {
            val behaelter = Behaelter(context, tresor)
            server.jetzt = behaelter.uhr.jetzt().wand
            fun wechsle(kennung: String) {
                server.sammlung = kennung
                behaelter.einstellungen.verbinde(
                    Serveradresse.lese(server.adresse)!!, server.schluessel, Sammlung(kennung, "Probe", "aufloesen"),
                )
            }
            // Eigene Namen je Lauf, damit keine Datenbank eines anderen Tests mitspielt.
            val erste = "probe-${System.nanoTime()}"
            val zweite = "$erste-b".take(40)
            wechsle(erste)
            val id = runBlocking {
                val speicher = behaelter.speicher(erste)
                val a = speicher.beginne("regalfoto", Standort("K03", "B2"))
                speicher.fuegeHinzu(a, Umgebung.bildOhneServer())
                speicher.schliesse(a)
                a
            }
            wechsle(zweite)
            runBlocking { behaelter.gleicheAb() }
            assertEquals(emptyList<String>(), server.aufnahmen.keys.toList())
            wechsle(erste)
            runBlocking { behaelter.gleicheAb() }
            assertEquals(listOf(id), server.aufnahmen.keys.toList())
            assertEquals(emptyList<String>(), server.verstoesse)
        } finally {
            server.stoppe()
        }
    }
}
