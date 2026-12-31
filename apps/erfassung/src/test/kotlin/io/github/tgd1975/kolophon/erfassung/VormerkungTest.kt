package io.github.tgd1975.kolophon.erfassung

import io.github.tgd1975.kolophon.api.Eingabe
import io.github.tgd1975.kolophon.api.Standort
import io.github.tgd1975.kolophon.erfassung.ui.beobachte
import kotlinx.coroutines.flow.first
import kotlinx.coroutines.runBlocking
import kotlinx.serialization.json.jsonArray
import kotlinx.serialization.json.jsonObject
import kotlinx.serialization.json.jsonPrimitive
import org.junit.After
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.RobolectricTestRunner
import java.io.File

/** Eine Vormerkung im Foto darf nicht still verloren gehen. */
@RunWith(RobolectricTestRunner::class)
class VormerkungTest {
    private val u = Umgebung()
    private val server = u.server

    @After fun ende() = u.ende()

    private fun stand() = runBlocking { beobachte(u.db).first() }

    private fun buch(vorderseiten: Int, markiereErste: Boolean): Pair<String, List<String>> = runBlocking {
        val aufnahme = u.speicher.beginne("buch", Standort("K03"))
        val bilder = mutableListOf<String>()
        repeat(vorderseiten) {
            bilder += u.speicher.fuegeHinzu(aufnahme, u.bild(), "vorderseite")
            if (it == 0 && markiereErste) u.speicher.gib(Eingabe.Vorgemerkt(bild = bilder.first()))
        }
        aufnahme to bilder
    }

    @Test
    fun ersetzenBehaeltDasVorgemerkteFotoUndLaedtEsMitHoch() {
        val (aufnahme, bilder) = buch(2, markiereErste = true)
        val jetzt = stand().bilderVon(aufnahme)
        assertEquals(bilder, jetzt.map { it.id })
        assertEquals("nur das neue gilt als Vorderseite", listOf(null, "vorderseite"), jetzt.map { it.seite })
        assertTrue(jetzt.all { File(it.datei!!).exists() })
        runBlocking {
            u.speicher.setzeBarcode(aufnahme, "9783000000010")
            u.speicher.schliesse(aufnahme)
        }
        u.laufe()
        val gesendet = server.aufnahmen.getValue(aufnahme).abschluss!!.getValue("bilder").jsonArray.map { it.jsonObject }
        assertEquals(bilder, gesendet.map { it.getValue("bild").jsonPrimitive.content })
        assertEquals("Der Barcode gehört zum neuen Foto", "9783000000010", gesendet[1]["barcode"]?.jsonPrimitive?.content)
    }

    @Test
    fun ohneVormerkungWirdDasAlteFotoErsetzt() {
        val (aufnahme, bilder) = buch(2, markiereErste = false)
        assertEquals(listOf(bilder[1]), stand().bilderVon(aufnahme).map { it.id })
    }

    /** Auch wenn die Eingabe längst verarbeitet und vergessen ist, weiß die App davon. */
    @Test
    fun markierteFotosBleibenBekannt() {
        val (_, bilder) = buch(1, markiereErste = true)
        u.laufe()
        u.uhr.vergehe(10_000)
        server.stand = server.jetzt + 60_000
        u.laufe()
        assertEquals(0, stand().ereignisse.size)
        assertEquals(setOf(bilder.single()), stand().markiert)
    }
}
