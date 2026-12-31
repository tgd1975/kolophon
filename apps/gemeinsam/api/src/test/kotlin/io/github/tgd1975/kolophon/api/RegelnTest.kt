package io.github.tgd1975.kolophon.api

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

class AdresseTest {
    @Test
    fun unverschluesseltNurZum127001() {
        assertEquals("http://127.0.0.1:8000", Serveradresse.lese(" http://127.0.0.1:8000/ ")?.text)
        assertTrue(Serveradresse.lese("http://127.0.0.1:8000")!!.ueberUsb)
        for (unerlaubt in listOf(
            "http://localhost:8000", "http://192.0.2.10:8000", "http://rechner.example:8000",
            "http://127.0.0.2:8000", "http://127.0.0.1.example:8000", "http://127.0.0.1@rechner.example/",
            "http://[::1]:8000", "ftp://127.0.0.1", "127.0.0.1:8000", "",
        )) {
            assertNull(unerlaubt, Serveradresse.lese(unerlaubt))
        }
    }

    @Test
    fun httpsUeberallMitBasispfad() {
        assertEquals("https://rechner.example/api", Serveradresse.lese("HTTPS://Rechner.example:443/api/")?.text)
        assertEquals("https://rechner.example:8443", Serveradresse.lese("https://rechner.example:8443")?.text)
        assertFalse(Serveradresse.lese("https://rechner.example")!!.ueberUsb)
    }

    @Test
    fun keineZugangsdatenAbfragenOderSprungmarken() {
        for (unerlaubt in listOf(
            "https://name@rechner.example", "https://rechner.example/?a=1", "https://rechner.example/#x",
            "https://", "https://rechner example", "https://rechner.example/../x",
        )) {
            assertNull(unerlaubt, Serveradresse.lese(unerlaubt))
        }
    }

    @Test
    fun gleicheAdresseInAndererSchreibweiseIstGleich() {
        assertEquals(Serveradresse.lese("http://127.0.0.1:80"), Serveradresse.lese("HTTP://127.0.0.1/"))
    }
}

class EtikettTest {
    @Test
    fun bodenUndKasten() {
        assertEquals(Etikett("sammlung-a", "K03", "B2"), Etikett.lese("sammlung-a/K03/B2"))
        assertEquals(Etikett("sammlung-a", "K03", null), Etikett.lese("sammlung-a/K03"))
        assertEquals(Etikett("sammlung-a", "K03", "B2"), Etikett.lese("sammlung-a/K03/B2\n"))
    }

    @Test
    fun fremderTextIstKeinEtikett() {
        for (text in listOf(
            "", "K03", "sammlung-a/K03/B2/4", "Sammlung-A/K03", "sammlung-a//B2", "sammlung-a/K 03",
            "https://rechner.example/seite", "9783000000010", "sammlung-a/" + "K".repeat(33),
        )) {
            assertNull(text, Etikett.lese(text))
        }
    }
}

class IsbnTest {
    @Test
    fun dreizehnStelligMitPruefziffer() {
        assertEquals("9783000000010", Isbn.lese("9783000000010"))
        assertEquals("9783000000010", Isbn.lese(" 978-3-00-000001-0 "))
        assertNull(Isbn.lese("9783000000011"))
        assertNull("kein Buchland", Isbn.lese("4006381333931"))
    }

    @Test
    fun zehnStelligeWerdenUmgerechnet() {
        assertEquals("9783000000010", Isbn.lese("3-00-000001-1"))
        assertEquals("9780000000064", Isbn.lese("000000006X"))
        assertNull(Isbn.lese("3000000012"))
        assertNull(Isbn.lese("12345"))
    }
}

class ZeitTest {
    @Test
    fun utcMitZ() {
        assertEquals("1970-01-01T00:00:01Z", Zeit.text(1_000))
        assertEquals("1970-01-01T00:00:01.500Z", Zeit.text(1_500))
        assertEquals(1_500L, Zeit.millis("1970-01-01T00:00:01.500Z"))
        assertEquals(1_000_000L, Zeit.millis("1970-01-01T00:16:40Z"))
    }
}

class BereinigtTest {
    @Test
    fun randWegLeerIstNullUndBegrenzt() {
        assertEquals("Ein Titel", bereinigt("  Ein Titel\n"))
        assertNull(bereinigt("   \n "))
        assertNull(bereinigt(null))
        assertEquals(500, bereinigt("x".repeat(600))!!.length)
    }

    @Test
    fun zerschneidetKeinZeichen() {
        val buch = "\uD83D\uDCD6"
        assertEquals("a", bereinigt("a$buch", laenge = 2))
    }
}
