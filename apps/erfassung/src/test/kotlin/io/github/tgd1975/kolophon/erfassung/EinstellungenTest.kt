package io.github.tgd1975.kolophon.erfassung

import android.content.Context
import androidx.test.core.app.ApplicationProvider
import io.github.tgd1975.kolophon.api.Sammlung
import io.github.tgd1975.kolophon.api.Serveradresse
import io.github.tgd1975.kolophon.api.Standort
import io.github.tgd1975.kolophon.erfassung.daten.Einstellungen
import io.github.tgd1975.kolophon.erfassung.daten.Tresor
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNotEquals
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.RobolectricTestRunner
import javax.crypto.KeyGenerator

@RunWith(RobolectricTestRunner::class)
class EinstellungenTest {
    private val context: Context = ApplicationProvider.getApplicationContext()
    private val werte = context.getSharedPreferences("test", Context.MODE_PRIVATE)
    private val schluessel = KeyGenerator.getInstance("AES").apply { init(256) }.generateKey()
    private val tresor = Tresor { schluessel }
    private val e = Einstellungen(werte, tresor)

    private val usb = Serveradresse.lese("http://127.0.0.1:8000")!!
    private val wlan = Serveradresse.lese("https://rechner.example")!!
    private val sammlung = Sammlung("probe-a", "Probesammlung", "aufloesen")
    private val geheim = "nur-im-test"

    @Test
    fun schluesselLiegtVerschluesseltUndGiltNurFuerSeineAdresse() {
        e.verbinde(usb, geheim, sammlung)
        assertEquals(geheim, Einstellungen(werte, tresor).schluessel())
        assertTrue(werte.all.values.none { it.toString().contains(geheim) })
        // Wird nur die Adresse in der Datei geändert, lässt sich der Schlüssel nicht mehr öffnen.
        werte.edit().putString("adresse", wlan.text).commit()
        assertNull(e.schluessel())
    }

    @Test
    fun andereAdresseLoeschtDenSchluessel() {
        e.verbinde(usb, geheim, sammlung)
        e.setzeAdresse(usb)
        assertEquals(geheim, e.schluessel())
        e.setzeAdresse(wlan)
        assertNull(e.schluessel())
        e.setzeAdresse(usb)
        assertNull("auch zurück bleibt er weg", e.schluessel())
    }

    @Test
    fun tresorMerktVeraenderungUndFremdenZusatz() {
        val zu = tresor.verschliesse(geheim, usb.text)
        assertEquals(geheim, tresor.oeffne(zu, usb.text))
        assertNotEquals(zu, tresor.verschliesse(geheim, usb.text))
        assertNull(tresor.oeffne(zu, wlan.text))
        assertNull(tresor.oeffne(zu.dropLast(4) + "AAAA", usb.text))
        assertNull(tresor.oeffne("kein base64!", usb.text))
    }

    @Test
    fun geraetBleibtUndStandortGehoertZurSammlung() {
        val geraet = e.geraet
        assertTrue(Regex("[0-9a-f-]{36}").matches(geraet))
        assertEquals(geraet, Einstellungen(werte, tresor).geraet)
        e.verbinde(usb, geheim, sammlung)
        e.standort = Standort("K03", "B2")
        assertEquals(Standort("K03", "B2"), Einstellungen(werte, tresor).standort)
        e.verbinde(usb, geheim, Sammlung("probe-b", "Andere", "aufloesen"))
        assertNull(e.standort)
    }
}
