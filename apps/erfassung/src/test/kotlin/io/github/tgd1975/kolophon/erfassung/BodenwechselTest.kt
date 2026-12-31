package io.github.tgd1975.kolophon.erfassung

import io.github.tgd1975.kolophon.api.Standort
import io.github.tgd1975.kolophon.erfassung.fach.Bodenstand
import io.github.tgd1975.kolophon.erfassung.fach.Rohbilder
import io.github.tgd1975.kolophon.erfassung.fach.bodenstand
import io.github.tgd1975.kolophon.erfassung.fach.einzigesSeinesBodens
import io.github.tgd1975.kolophon.erfassung.ui.beobachte
import kotlinx.coroutines.flow.first
import kotlinx.coroutines.runBlocking
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.jsonArray
import kotlinx.serialization.json.jsonObject
import kotlinx.serialization.json.jsonPrimitive
import org.junit.After
import org.junit.Assert.assertEquals
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.RobolectricTestRunner

/** R1: Beim ganzen Kasten sagt der Mensch, wann der nächste Boden beginnt. */
@RunWith(RobolectricTestRunner::class)
class BodenwechselTest {
    private val u = Umgebung()
    private val server = u.server
    private val rohbilder get() = Rohbilder(u.dateien, u.uhr)

    @After fun ende() = u.ende()

    /** Auslösen wie in der App: erst liegt das Rohbild. */
    private fun loeseAus(): String = runBlocking {
        u.uhr.vergehe(1_000)
        val ziel = u.speicher.zuletztBegonnene(rohbilder, "kasten", Standort("K03"), null)
        u.speicher.merkeRohbild(rohbilder, "foto-${u.uhr.wahr}".toByteArray(), 0, "kasten", Standort("K03"), null, null, ziel)
    }

    private fun trageEin() = runBlocking {
        for (auftrag in rohbilder.offene()) {
            rohbilder.verarbeite(u.speicher, auftrag) { jpeg, _ -> u.bild(String(jpeg)) }
        }
    }

    private fun foto(): String = loeseAus().also { trageEin() }

    private fun kasten() = runBlocking { u.zugriff.aufnahmen() }.single { it.art == "kasten" }.id

    private fun naechsterBoden() = runBlocking { u.speicher.naechsterBoden(kasten()) }

    private fun schliesseUndSende() {
        runBlocking { u.speicher.schliesse(kasten()) }
        u.laufe()
    }

    private fun gesendet(): List<JsonObject> =
        server.aufnahmen.values.single().abschluss!!.getValue("bilder").jsonArray.map { it.jsonObject }

    private fun zeichen() = gesendet().map { it["naechster_boden"]?.jsonPrimitive?.content }

    private fun stand() = runBlocking {
        val stand = beobachte(u.db).first()
        val a = stand.offene("kasten")!!
        stand.bodenstand(a.id)
    }

    @Test
    fun nurDasErsteFotoDanachTraegtDasZeichen() {
        foto()
        naechsterBoden()
        foto()
        foto()
        schliesseUndSende()
        assertEquals(listOf(null, "true", null), zeichen())
    }

    @Test
    fun anzeigeZaehltBodenUndSeineFotos() {
        foto()
        foto()
        assertEquals(Bodenstand(1, 2), stand())
        naechsterBoden()
        assertEquals(Bodenstand(2, 0), stand())
        // Ausgelöst, aber noch nicht eingetragen: der Boden bleibt.
        loeseAus()
        assertEquals(Bodenstand(2, 0), stand())
        trageEin()
        assertEquals(Bodenstand(2, 1), stand())
        naechsterBoden()
        naechsterBoden()
        assertEquals(Bodenstand(3, 0), stand())
    }

    @Test
    fun uebersteht_NeustartZwischenKnopfFotoUndEintragen() {
        foto()
        naechsterBoden()
        u.neustartDerApp()
        assertEquals(Bodenstand(2, 0), stand())
        loeseAus()
        u.neustartDerApp()
        trageEin()
        foto()
        schliesseUndSende()
        assertEquals(listOf(null, "true", null), zeichen())
    }

    @Test
    fun weglassenGibtDasZeichenAnDasNaechsteBildWeiter() {
        foto()
        naechsterBoden()
        val weg = foto()
        val naechstes = foto()
        server.stoerung = { if (it.endsWith("/bilder/$weg")) server.fehler(422, "ortsdaten_enthalten") else null }
        schliesseUndSende()
        runBlocking { u.speicher.lasseWeg(kasten()) }
        u.laufe()
        assertEquals(listOf(null, "true"), zeichen())
        assertEquals(naechstes, gesendet()[1].getValue("bild").jsonPrimitive.content)
    }

    @Test
    fun weglassenDesLetztenBildsVerwirftDenLeerenBoden() {
        foto()
        naechsterBoden()
        val weg = foto()
        server.stoerung = { if (it.endsWith("/bilder/$weg")) server.fehler(422, "ortsdaten_enthalten") else null }
        schliesseUndSende()
        runBlocking { u.speicher.lasseWeg(kasten()) }
        u.laufe()
        assertEquals(listOf(null), zeichen())
    }

    @Test
    fun verwerfenNimmtDasWartendeZeichenMit() {
        foto()
        naechsterBoden()
        runBlocking { u.speicher.verwerfe(kasten()) }
        foto()
        assertEquals(Bodenstand(1, 1), stand())
        schliesseUndSende()
        assertEquals(listOf(null), zeichen())
    }

    /** TN2: Ein Regalfoto dazwischen nimmt das wartende Zeichen nicht mit. */
    @Test
    fun einRegalfotoDazwischenNimmtDasZeichenNicht() {
        foto()
        naechsterBoden()
        runBlocking {
            u.speicher.merkeRohbild(rohbilder, "regal".toByteArray(), 0, "regalfoto", Standort("K03", "B1"), null, null)
        }
        trageEin()
        foto()
        schliesseUndSendeKasten()
        assertEquals(listOf(null, "true"), zeichenDesKastens())
        val regalfoto = server.aufnahmen.values.single { it.anlegen["art"]!!.jsonPrimitive.content == "regalfoto" }
        val bild = regalfoto.abschluss!!.getValue("bilder").jsonArray.single().jsonObject
        assertEquals("ein Regalfoto beginnt keinen Boden", null, bild["naechster_boden"])
    }

    /** A-42 */
    @Test
    fun einBodenOhneFotoLaesstSichZuruecknehmen() {
        foto()
        naechsterBoden()
        runBlocking { u.speicher.nimmBodenwechselZurueck(kasten()) }
        assertEquals(Bodenstand(1, 1), stand())
        foto()
        schliesseUndSende()
        assertEquals(listOf(null, null), zeichen())
    }

    /** N2: Ohne dieses Foto hätte der Kasten einen Boden weniger. */
    @Test
    fun einzigesFotoEinesBodens() {
        val bilder = listOf("a", "b", "c", "d")
        fun einzige(wechsel: Set<String>, liste: List<String> = bilder) =
            liste.filter { einzigesSeinesBodens(liste, wechsel, it) }
        assertEquals("ohne Zeichen ein Boden", emptyList<String>(), einzige(emptySet()))
        assertEquals("je Foto ein Boden", bilder, einzige(setOf("b", "c", "d")))
        assertEquals("das erste Foto allein", listOf("a"), einzige(setOf("b")))
        assertEquals("in der Mitte", listOf("b"), einzige(setOf("b", "c"), listOf("a1", "a", "b", "c", "d")))
        assertEquals("am Ende", listOf("d"), einzige(setOf("c", "d"), listOf("a", "b", "c", "d")).filter { it == "d" })
    }

    private fun kastenAufnahme() = runBlocking { u.zugriff.aufnahmen() }.single { it.art == "kasten" }.id

    private fun schliesseUndSendeKasten() {
        runBlocking { u.speicher.schliesse(kastenAufnahme()) }
        u.laufe()
    }

    private fun zeichenDesKastens() = server.aufnahmen.getValue(kastenAufnahme()).abschluss!!.getValue("bilder").jsonArray
        .map { it.jsonObject["naechster_boden"]?.jsonPrimitive?.content }

    @Test
    fun einBildDasNichtDaIstZaehltAlsLeererBoden() {
        assertEquals(Bodenstand(1, 3), bodenstand(listOf("a", "b", "c"), emptySet(), false))
        assertEquals(Bodenstand(2, 2), bodenstand(listOf("a", "b", "c"), setOf("b"), false))
        assertEquals(Bodenstand(3, 0), bodenstand(listOf("a", "b"), setOf("b"), true))
        assertEquals(Bodenstand(3, 0), bodenstand(listOf("a", "b"), setOf("b", "x"), false))
    }
}
