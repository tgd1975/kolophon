package io.github.tgd1975.kolophon.erfassung

import android.app.Application
import android.content.Context
import android.graphics.Bitmap
import android.graphics.Color
import androidx.compose.ui.test.assertCountEquals
import androidx.compose.ui.test.getUnclippedBoundsInRoot
import androidx.compose.ui.test.hasContentDescription
import androidx.compose.ui.test.hasText
import androidx.compose.ui.test.junit4.createComposeRule
import androidx.compose.ui.test.onAllNodesWithContentDescription
import androidx.compose.ui.test.onAllNodesWithText
import androidx.compose.ui.test.onFirst
import androidx.compose.ui.test.onNodeWithText
import androidx.compose.ui.test.performClick
import androidx.compose.ui.test.performScrollTo
import androidx.test.core.app.ApplicationProvider
import io.github.tgd1975.kolophon.api.Sammlung
import io.github.tgd1975.kolophon.api.VertragJson
import io.github.tgd1975.kolophon.erfassung.ui.AppModell
import io.github.tgd1975.kolophon.erfassung.ui.Rahmen
import io.github.tgd1975.kolophon.erfassung.ui.Seite
import kotlinx.coroutines.flow.first
import kotlinx.coroutines.runBlocking
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Before
import org.junit.Rule
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.RobolectricTestRunner
import org.robolectric.annotation.Config
import org.robolectric.annotation.GraphicsMode

/** Posteingang und Buchseite bei umgestellten Büchern. */
@RunWith(RobolectricTestRunner::class)
@GraphicsMode(GraphicsMode.Mode.NATIVE)
@Config(qualifiers = "w411dp-h2000dp-xhdpi")
class UmstellungOberflaecheTest {
    @get:Rule val regel = createComposeRule()

    private val app: KolophonApp = ApplicationProvider.getApplicationContext<Application>() as KolophonApp

    private val sammlung get() = app.behaelter.einstellungen.sammlung!!.kennung

    private val db get() = app.behaelter.datenbank(sammlung)

    @Before
    fun richteEin() {
        val sammlung = Sammlung("probe-${System.nanoTime()}", "Probe", "aufloesen")
        app.getSharedPreferences("einstellungen", Context.MODE_PRIVATE).edit()
            .putString("sammlung", VertragJson.encodeToString(Sammlung.serializer(), sammlung))
            .commit()
    }

    /** Nur diese Einträge des Beispiels, samt ihren Rückenbildern. */
    private fun modell(vararg kennungen: String, zusaetzlich: List<JsonObject> = emptyList()): AppModell {
        runBlocking {
            Umstellbeispiel.zeilen.filter { it.kennung in kennungen }.forEach { db.zugriff().setze(it) }
            zusaetzlich.forEach { db.zugriff().setze(Umstellbeispiel.zeile(it)) }
        }
        for (summe in listOf(Umstellbeispiel.BILD_VORHER, Umstellbeispiel.BILD_SICHTUNG, Umstellbeispiel.BILD_NACHHER)) {
            val datei = app.behaelter.dateien(sammlung).vomServer(summe, "klein")
            datei.parentFile!!.mkdirs()
            val bild = Bitmap.createBitmap(40, 160, Bitmap.Config.ARGB_8888).apply { eraseColor(Color.GRAY) }
            datei.outputStream().use { bild.compress(Bitmap.CompressFormat.PNG, 100, it) }
        }
        val modell = AppModell(app)
        regel.setContent { Rahmen(modell) }
        return modell
    }

    private fun zeige(text: String) = regel.waitUntil(5_000) {
        regel.onAllNodes(hasText(text, substring = true), useUnmergedTree = true).fetchSemanticsNodes().isNotEmpty()
    }

    private fun zeigeBild(beschreibung: String) = regel.waitUntil(5_000) {
        regel.onAllNodes(hasContentDescription(beschreibung), useUnmergedTree = true)
            .fetchSemanticsNodes().isNotEmpty()
    }

    private fun tippe(text: String) {
        zeige(text)
        regel.onNodeWithText(text).performScrollTo().performClick()
        regel.waitForIdle()
    }

    private fun gesendet() = runBlocking { db.zugriff().beobachteEreignisse().first() }

    private fun warteAufEingabe() = regel.waitUntil(5_000) { gesendet().isNotEmpty() }

    private fun oeffne(modell: AppModell, seite: Seite) {
        regel.runOnUiThread { modell.oeffne(seite) }
        regel.waitForIdle()
    }

    @Test
    fun derPosteingangZeigtBeidePlaetzeBeideRueckenUndDenVergleich() {
        val modell = modell(Umstellbeispiel.UNKLAR)
        oeffne(modell, Seite.Posteingang)
        zeige("Nicht sicher, ob die Rücken zusammenpassen.")
        zeige("Kasten R1-A · Boden B1 · Reihe 1 · Platz 4")
        zeige("Kasten R1-B · Boden B2 · Reihe 1 · Platz 2")
        zeige("Nachher")
        zeigeBild("Rücken vorher")
        zeigeBild("Rücken nachher")
        // Das Buch steht noch dort, wohin es umgestellt wurde.
        regel.onAllNodesWithText("Jetzt:", substring = true, useUnmergedTree = true).assertCountEquals(0)
    }

    /** Regel 13: Das unbestätigte „unklar“ bleibt stehen, auch wenn das Buch inzwischen weitergewandert ist. */
    @Test
    fun stehtDasBuchInzwischenWoandersNenntDieKarteAuchDas() {
        val woanders = Json.parseToJsonElement("""{"kasten":"R1-C","boden":"B3"}""")
        val modell = modell(
            zusaetzlich = listOf(Umstellbeispiel.meldung(Umstellbeispiel.UNKLAR, "standort" to woanders)),
        )
        oeffne(modell, Seite.Posteingang)
        zeige("Kasten R1-B · Boden B2 · Reihe 1 · Platz 2")
        zeige("Jetzt: Kasten R1-C · Boden B3")
    }

    private fun marken(anzahl: Int) {
        regel.waitUntil(5_000) {
            regel.onAllNodesWithText("vorgemerkt", useUnmergedTree = true).fetchSemanticsNodes().size >= anzahl
        }
        regel.onAllNodesWithText("vorgemerkt", useUnmergedTree = true).assertCountEquals(anzahl)
    }

    @Test
    fun dieKarteUmgestelltNenntDieVormerkung() {
        val gesperrt = Umstellbeispiel.meldung(Umstellbeispiel.UNKLAR, "vorgemerkt" to JsonPrimitive(true))
        val modell = modell(zusaetzlich = listOf(gesperrt))
        oeffne(modell, Seite.Posteingang)
        zeige("Nicht sicher")
        // Einmal an der Zeile unter den offenen Fragen, einmal an der Karte „Umgestellt“.
        marken(2)
    }

    @Test
    fun einVorgemerkterKandidatIstAlsSolcherZuSehen() {
        val modell = modell(
            Umstellbeispiel.FRAGE,
            zusaetzlich = listOf(Umstellbeispiel.buch(25, "R1-A", vorgemerkt = true)),
        )
        oeffne(modell, Seite.Posteingang)
        zeige("Welches Buch ist das?")
        // Einmal am Buch unter den offenen Fragen, einmal am Kandidaten.
        marken(2)
    }

    @Test
    fun fehltEinFotoStehtDasDort() {
        val modell = modell(Umstellbeispiel.OHNE_BILD)
        oeffne(modell, Seite.Posteingang)
        zeige("Nicht vergleichbar: Ein Foto vom Rücken fehlt.")
        zeige("Kein Foto")
        zeigeBild("Rücken vorher")
        regel.onAllNodesWithContentDescription("Rücken nachher", useUnmergedTree = true).assertCountEquals(0)
    }

    @Test
    fun dochZweiBuecherImPosteingangFragtNachUndSendet() {
        val modell = modell(Umstellbeispiel.UNKLAR)
        oeffne(modell, Seite.Posteingang)
        tippe("Doch zwei Bücher")
        assertEquals(0, gesendet().size)
        regel.onNodeWithText("Ja, zwei").performClick()
        warteAufEingabe()
        assertEquals("doch_zwei_buecher", gesendet().single().art)
        assertEquals("""{"umstellung":"${Umstellbeispiel.UMSTELLUNG_UNKLAR}"}""", gesendet().single().daten)
        regel.waitUntil(5_000) {
            regel.onAllNodesWithText("Doch zwei Bücher").fetchSemanticsNodes().isEmpty()
        }
    }

    @Test
    fun beiPassendenRueckenGehtEsNurBeimBuch() {
        val modell = modell(Umstellbeispiel.PASST)
        oeffne(modell, Seite.Posteingang)
        regel.onAllNodesWithText("Doch zwei Bücher").assertCountEquals(0)
        oeffne(modell, Seite.Buch(Umstellbeispiel.PASST))
        zeige("Die Rücken passen zusammen.")
        tippe("Doch zwei Bücher")
        regel.onNodeWithText("Ja, zwei").performClick()
        warteAufEingabe()
        assertEquals(
            """{"umstellung":"${Umstellbeispiel.UMSTELLUNG_PASST}"}""", gesendet().single().daten,
        )
        zeige("Als zwei Bücher gemeldet.")
    }

    @Test
    fun beiEinerFrageWirdEinKandidatGewaehlt() {
        val modell = modell(Umstellbeispiel.FRAGE)
        oeffne(modell, Seite.Posteingang)
        zeige("Welches Buch ist das?")
        zeige("Mehrere Bücher kommen in Frage.")
        zeigeBild("Rücken gerade gesehen")
        zeige("Kasten R1-C · Boden B1")
        regel.onAllNodesWithText("Das ist es").assertCountEquals(2)
        regel.onAllNodesWithText("Das ist es").onFirst().performScrollTo().performClick()
        warteAufEingabe()
        assertEquals(
            """{"frage":"${Umstellbeispiel.FRAGE}","gemeint":"${Umstellbeispiel.KANDIDAT}"}""",
            gesendet().single().daten,
        )
        regel.waitUntil(5_000) { regel.onAllNodesWithText("Das ist es").fetchSemanticsNodes().isEmpty() }
    }

    @Test
    fun derZweiteKandidatSendetSeineKennung() {
        val modell = modell(Umstellbeispiel.FRAGE)
        oeffne(modell, Seite.Posteingang)
        zeige("Kasten R1-C · Boden B1")
        regel.onAllNodesWithText("Das ist es")[1].performScrollTo().performClick()
        warteAufEingabe()
        assertEquals(
            """{"frage":"${Umstellbeispiel.FRAGE}","gemeint":"${Umstellbeispiel.ZWEITER_KANDIDAT}"}""",
            gesendet().single().daten,
        )
    }

    @Test
    fun abbrechenSendetInBeidenRueckfragenNichts() {
        val modell = modell(Umstellbeispiel.UNKLAR, Umstellbeispiel.FRAGE_WOHNUNG)
        oeffne(modell, Seite.Posteingang)
        for ((knopf, ja) in listOf("Doch zwei Bücher" to "Ja, zwei", "Keines davon" to "Ja, ein eigenes Buch")) {
            tippe(knopf)
            zeige(ja)
            regel.onNodeWithText("Abbrechen").performClick()
            regel.waitForIdle()
            regel.onAllNodesWithText(ja).assertCountEquals(0)
            regel.onNodeWithText(knopf).assertExists()
        }
        // Gespeichert würde im Hintergrund: dafür Zeit lassen.
        repeat(5) {
            Thread.sleep(100)
            regel.waitForIdle()
        }
        assertEquals(0, gesendet().size)
    }

    @Test
    fun jedeSpalteNenntIhrenPlatz() {
        val modell = modell(Umstellbeispiel.UNKLAR)
        oeffne(modell, Seite.Posteingang)
        zeige("Nachher")
        fun links(text: String) = regel.onNodeWithText(text, useUnmergedTree = true).getUnclippedBoundsInRoot().left
        assertEquals(links("Vorher"), links("Kasten R1-A · Boden B1 · Reihe 1 · Platz 4"))
        assertEquals(links("Nachher"), links("Kasten R1-B · Boden B2 · Reihe 1 · Platz 2"))
        assertTrue(links("Vorher") < links("Nachher"))
    }

    @Test
    fun keinesDavonFragtNachUndSendetNull() {
        val modell = modell(Umstellbeispiel.FRAGE_WOHNUNG)
        oeffne(modell, Seite.Posteingang)
        zeige("Vielleicht steht es in einer anderen Wohnung.")
        tippe("Keines davon")
        assertEquals(0, gesendet().size)
        regel.onNodeWithText("Ja, ein eigenes Buch").performClick()
        warteAufEingabe()
        assertEquals("""{"frage":"${Umstellbeispiel.FRAGE_WOHNUNG}","gemeint":null}""", gesendet().single().daten)
    }

    @Test
    @Config(qualifiers = "+night")
    fun auchDunkelStehtAllesDa() {
        val modell = modell(Umstellbeispiel.UNKLAR, Umstellbeispiel.FRAGE)
        oeffne(modell, Seite.Posteingang)
        tippe("Doch zwei Bücher")
        zeige("Zusammenlegen lässt sich das nicht mehr.")
    }
}
