package io.github.tgd1975.kolophon.erfassung

import io.github.tgd1975.kolophon.api.Eingabe
import io.github.tgd1975.kolophon.api.Standort
import io.github.tgd1975.kolophon.erfassung.daten.EintragZeile
import io.github.tgd1975.kolophon.erfassung.daten.Quelle
import io.github.tgd1975.kolophon.erfassung.daten.Zustand
import io.github.tgd1975.kolophon.erfassung.fach.Posteingang
import io.github.tgd1975.kolophon.erfassung.fach.Sicht
import kotlinx.coroutines.flow.first
import kotlinx.coroutines.runBlocking
import kotlinx.serialization.json.JsonNull
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.jsonObject
import org.junit.After
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.RobolectricTestRunner

/** Umgestellt oder doppelt: was im Posteingang steht, was gesendet wird und was bis dahin gilt. */
@RunWith(RobolectricTestRunner::class)
class UmstellungTest {
    private val u = Umgebung()

    private val von = Standort("R1-A", "B1", reihe = 1, position = 4)
    private val nach = Standort("R1-B", "B2", reihe = 1, position = 2)

    @After
    fun ende() = u.ende()

    private fun hole() {
        u.server.rueckmeldungen += Umstellbeispiel.meldungen
        u.laufe()
    }

    private fun ereignisse() = runBlocking { u.zugriff.beobachteEreignisse().first() }

    private fun buecher() = Sicht.buecher(runBlocking { u.zugriff.eintraege() }, ereignisse())

    private fun posteingang() =
        Posteingang.aus(runBlocking { u.zugriff.eintraege() }, buecher(), ereignisse())

    private fun gib(eingabe: Eingabe) = runBlocking { u.speicher.gib(eingabe) }

    @Test
    fun imPosteingangStehenNurUnklareUndOffeneFragen() {
        hole()
        val p = posteingang()
        assertEquals(listOf(Umstellbeispiel.UNKLAR, Umstellbeispiel.OHNE_BILD), p.umgestellt.map { it.exemplar })
        assertEquals(
            setOf(Umstellbeispiel.FRAGE, Umstellbeispiel.FRAGE_WOHNUNG), p.fragen.map { it.kennung }.toSet(),
        )
        // Bei passenden Rücken steht nichts im Posteingang, beim Buch aber schon.
        val passt = buecher().getValue(Umstellbeispiel.PASST).umgestellt!!
        assertEquals(Umstellbeispiel.UMSTELLUNG_PASST, passt.umstellung)
        assertEquals(von to nach, passt.von to passt.nach)
    }

    @Test
    fun ohneNetzSindBeideRueckenUndDieKandidatenAmHandy() {
        for (n in listOf("1", "2", "3")) u.server.bilder[n.repeat(64)] = byteArrayOf(1)
        hole()
        for (summe in u.server.bilder.keys) assertTrue(summe, u.dateien.vomServer(summe, "klein").exists())
    }

    /** Beide Bilder nennt sonst nichts: Auch diese Felder werden geholt. */
    @Test
    fun einRueckenDenNurDieUmstellungNenntWirdGeholt() {
        val summen = listOf("4".repeat(64), "5".repeat(64))
        summen.forEach { u.server.bilder[it] = byteArrayOf(1) }
        val umgestellt = Umstellbeispiel.meldung(Umstellbeispiel.UNKLAR)
            .getValue("daten").jsonObject.getValue("umgestellt").jsonObject
        val eigene = mapOf(
            "ruecken_bild_vorher" to JsonPrimitive(summen[0]),
            "ruecken_bild_nachher" to JsonPrimitive(summen[1]),
        )
        u.server.rueckmeldungen +=
            Umstellbeispiel.meldung(Umstellbeispiel.UNKLAR, "umgestellt" to JsonObject(umgestellt + eigene))
        u.laufe()
        for (summe in summen) assertTrue(summe, u.dateien.vomServer(summe, "klein").exists())
    }

    @Test
    fun dochZweiBuecherWartetOhneNetzUndGehtSpaeter() {
        hole()
        u.server.netzAus = true
        gib(Eingabe.DochZweiBuecher(Umstellbeispiel.UMSTELLUNG_UNKLAR))
        u.laufe()
        assertTrue(u.server.ereignisse.isEmpty())
        assertEquals(Zustand.WARTET, ereignisse().single().zustand)
        // Bis dahin gilt schon am Handy: Das alte Buch steht wieder am alten Platz, der Hinweis ist weg.
        val buch = buecher().getValue(Umstellbeispiel.UNKLAR)
        assertEquals(von, buch.standort)
        assertNull(buch.umgestellt)
        assertTrue(buch.getrennt)
        assertTrue(buch.ausstehend)
        assertEquals(listOf(Umstellbeispiel.OHNE_BILD), posteingang().umgestellt.map { it.exemplar })
        assertNotNull(buecher().getValue(Umstellbeispiel.PASST).umgestellt)

        u.neustartDerApp()
        u.server.netzAus = false
        u.laufe()
        val gesendet = u.server.ereignisse.values.single()
        assertEquals(JsonPrimitive("doch_zwei_buecher"), gesendet["art"])
        assertEquals(
            JsonPrimitive(Umstellbeispiel.UMSTELLUNG_UNKLAR), gesendet.getValue("daten").jsonObject["umstellung"],
        )
        // Gesendet, aber noch nicht gerechnet: Am Handy gilt es weiter.
        assertEquals(Zustand.GESENDET, ereignisse().single().zustand)
        val danach = buecher().getValue(Umstellbeispiel.UNKLAR)
        assertNull(danach.umgestellt)
        assertEquals(von, danach.standort)
        assertTrue(danach.getrennt)
    }

    /** Regel 13: Der Hinweis entfällt nur mit Standort, Freigabe, Trennen oder Zurückstellen. */
    @Test
    fun korrekturUndBestaetigteAusgabeLassenDenHinweisStehen() {
        hole()
        gib(Eingabe.AngabeKorrigiert(Umstellbeispiel.UNKLAR, "titel", JsonPrimitive("Ein anderer Titel")))
        gib(Eingabe.AusgabeBestaetigt(Umstellbeispiel.UNKLAR, Umstellbeispiel.KANDIDAT))
        val buch = buecher().getValue(Umstellbeispiel.UNKLAR)
        assertEquals("Ein anderer Titel", buch.titel)
        assertTrue(buch.bestaetigt)
        assertNotNull(buch.umgestellt)
    }

    @Test
    fun eineBeantworteteFrageWirdNichtNochmalGestellt() {
        hole()
        u.server.netzAus = true
        gib(Eingabe.UmstellungGeklaert(Umstellbeispiel.FRAGE, Umstellbeispiel.KANDIDAT))
        gib(Eingabe.UmstellungGeklaert(Umstellbeispiel.FRAGE_WOHNUNG, null))
        u.laufe()
        assertTrue(posteingang().fragen.isEmpty())

        u.server.netzAus = false
        u.laufe()
        // Der nachgestellte Server prüft beide gegen das Schema; „keines davon“ steht als null drin.
        val daten = u.server.ereignisse.values.map { it.getValue("daten").jsonObject }
        assertEquals(
            listOf(JsonPrimitive(Umstellbeispiel.KANDIDAT), JsonNull), daten.map { it.getValue("gemeint") },
        )
        assertTrue(posteingang().fragen.isEmpty())
    }

    @Test
    fun nachEinerAblehnungIstAllesWiederDa() {
        hole()
        u.server.ablehnen["doch_zwei_buecher"] = "schema"
        u.server.ablehnen["umstellung_geklaert"] = "schema"
        gib(Eingabe.DochZweiBuecher(Umstellbeispiel.UMSTELLUNG_UNKLAR))
        gib(Eingabe.UmstellungGeklaert(Umstellbeispiel.FRAGE, null))
        u.laufe()
        assertEquals(2, posteingang().umgestellt.size)
        assertEquals(2, posteingang().fragen.size)
    }

    @Test
    fun einNeuerStandortVonHandNimmtDenHinweisUndGilt() {
        hole()
        val woanders = Standort("R1-C", "B3")
        gib(Eingabe.StandortGeaendert(Umstellbeispiel.UNKLAR, woanders))
        u.uhr.vergehe(1_000)
        gib(Eingabe.DochZweiBuecher(Umstellbeispiel.UMSTELLUNG_UNKLAR))
        val buch = buecher().getValue(Umstellbeispiel.UNKLAR)
        assertNull(buch.umgestellt)
        assertEquals(woanders, buch.standort)
    }

    @Test
    fun eineFreigabeNimmtDenHinweis() {
        hole()
        gib(Eingabe.Freigegeben("R1-B", "B2", listOf(Eingabe.Gesehen(Umstellbeispiel.UNKLAR, null))))
        assertNull(buecher().getValue(Umstellbeispiel.UNKLAR).umgestellt)
        assertNotNull(buecher().getValue(Umstellbeispiel.OHNE_BILD).umgestellt)
    }

    @Test
    fun eineUnlesbareUmstellfrageWirdGezaehlt() {
        val kaputt = EintragZeile(Quelle.RUECKMELDUNG, "umstellfrage", "x", 1, "2030-01-01T00:00:00Z", "{}", false)
        assertEquals(1, Sicht.unlesbare(listOf(kaputt)))
    }
}
