package io.github.tgd1975.kolophon.erfassung

import android.app.Application
import android.content.Context
import android.os.Looper
import androidx.compose.ui.test.assertIsDisplayed
import androidx.compose.ui.test.assertIsEnabled
import androidx.compose.ui.test.assertIsNotEnabled
import androidx.compose.ui.test.hasText
import androidx.compose.ui.test.junit4.createComposeRule
import androidx.compose.ui.test.onNodeWithText
import androidx.compose.ui.test.performClick
import androidx.compose.ui.test.performScrollTo
import androidx.compose.ui.test.performTextInput
import androidx.compose.ui.test.performTextReplacement
import androidx.test.core.app.ApplicationProvider
import io.github.tgd1975.kolophon.api.Eingabe
import io.github.tgd1975.kolophon.api.Sammlung
import io.github.tgd1975.kolophon.api.Standort
import io.github.tgd1975.kolophon.api.VertragJson
import io.github.tgd1975.kolophon.api.Zeit
import io.github.tgd1975.kolophon.erfassung.abgleich.Ablage
import io.github.tgd1975.kolophon.erfassung.daten.AblageZeile
import io.github.tgd1975.kolophon.erfassung.daten.EintragZeile
import io.github.tgd1975.kolophon.erfassung.daten.Quelle
import io.github.tgd1975.kolophon.erfassung.daten.schreibeLang
import io.github.tgd1975.kolophon.erfassung.ui.AppModell
import io.github.tgd1975.kolophon.erfassung.ui.Rahmen
import io.github.tgd1975.kolophon.erfassung.ui.Seite
import kotlinx.coroutines.runBlocking
import org.junit.Assert.assertEquals
import org.junit.Before
import org.junit.Rule
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.RobolectricTestRunner
import org.robolectric.Shadows.shadowOf
import org.robolectric.annotation.Config
import org.robolectric.annotation.GraphicsMode

private const val NAME = "Probesammlung"

private fun id(n: Int) = "00000000-0000-4000-8000-%012d".format(n)

/** Die Seiten selbst, ohne Gerät und ohne Server. */
@RunWith(RobolectricTestRunner::class)
@GraphicsMode(GraphicsMode.Mode.NATIVE)
@Config(qualifiers = "w411dp-h891dp-xhdpi")
class OberflaecheTest {
    @get:Rule val regel = createComposeRule()

    private val app: KolophonApp = ApplicationProvider.getApplicationContext<Application>() as KolophonApp

    @Before
    fun richteEin() {
        // Jede Methode hat ihre eigene Sammlung, damit keine die Datenbank der anderen sieht.
        val sammlung = Sammlung("probe-${System.nanoTime()}", NAME, "aufloesen")
        app.getSharedPreferences("einstellungen", Context.MODE_PRIVATE).edit()
            .putString("sammlung", VertragJson.encodeToString(Sammlung.serializer(), sammlung))
            .putString("standort", VertragJson.encodeToString(Standort.serializer(), Standort("K03", "B2")))
            .commit()
    }

    private val sammlung get() = app.behaelter.einstellungen.sammlung!!.kennung

    private val db get() = app.behaelter.datenbank(sammlung)

    private fun modell(vorher: suspend () -> Unit = {}): AppModell {
        runBlocking { vorher() }
        val modell = AppModell(app)
        regel.setContent { Rahmen(modell) }
        return modell
    }

    private fun eintrag(art: String, n: Int, daten: String) = runBlocking {
        db.zugriff().setze(EintragZeile(Quelle.RUECKMELDUNG, art, id(n), n.toLong(), Zeit.text(1_000), daten, false))
    }

    private fun buch(n: Int, vorgemerkt: Boolean = false) = eintrag(
        "buch", n,
        """{"exemplar":"${id(n)}","aufnahme":null,"standort":{"kasten":"K03"},"erkennung":"sicher",
        "bestaetigt":false,"autor":null,"titel":"Erfundenes Buch $n","verlag":null,"sprache":null,"schrift":null,
        "ausgabe":null,"vorschlaege":[],"vorgemerkt":$vorgemerkt,"ruecken_bild":null}""",
    )

    /**
     * Ein Dialog mit Textfeld, der erst per Tipp aufgeht, wird unter Robolectric nie ruhig. Dann die
     * Testuhr von Hand weiterstellen.
     */
    private fun vonHand(tun: () -> Unit) {
        regel.mainClock.autoAdvance = false
        tun()
        repeat(20) {
            regel.mainClock.advanceTimeByFrame()
            shadowOf(Looper.getMainLooper()).idle()
        }
    }

    private fun zeige(text: String) = regel.waitUntil(5_000) {
        regel.onAllNodes(hasText(text, substring = true)).fetchSemanticsNodes().isNotEmpty()
    }

    /** T19: Die aktive Sammlung steht auf jeder Seite. */
    @Test
    fun dieSammlungIstAufJederSeiteZuSehen() {
        val modell = modell()
        val seiten = listOf(
            Seite.Aufnehmen, Seite.Posteingang, Seite.Verkauf, Seite.Einrichtung, Seite.Warteschlange,
            Seite.StandortScan, Seite.Regalfoto, Seite.Kasten, Seite.Einzelbuch(null), Seite.Markieren(id(1)),
            Seite.Buch(id(1)), Seite.Boden("K03", "B2", null), Seite.Isbn(null),
        )
        for (seite in seiten) {
            regel.runOnUiThread { modell.oeffne(seite) }
            regel.waitForIdle()
            regel.onNodeWithText(NAME).assertIsDisplayed()
        }
    }

    /** P7: Ein eingegebener oder gelesener Barcode liegt sofort am Handy, nicht erst beim Abschluss. */
    @Test
    fun barcodeWirdSofortGespeichert() {
        var aufnahme = ""
        val modell = modell {
            val speicher = app.behaelter.speicher(sammlung)
            aufnahme = speicher.beginne("buch", Standort("K03"))
            speicher.fuegeHinzu(aufnahme, Umgebung.bildOhneServer(), "vorderseite")
        }
        regel.runOnUiThread { modell.oeffne(Seite.Einzelbuch(null)) }
        zeige("Buch fertig")
        vonHand { regel.onNodeWithText("Eingeben").performScrollTo().performClick() }
        vonHand { regel.onNodeWithText("8 bis 14 Ziffern").performTextInput("9783000000010") }
        vonHand { regel.onNodeWithText("Übernehmen").performClick() }
        regel.mainClock.autoAdvance = true
        regel.waitUntil(5_000) {
            runBlocking { db.zugriff().bilder(aufnahme) }.single().barcode == "9783000000010"
        }
    }

    /** P9 */
    @Test
    fun endgueltigGescheitertesWirdEigensGemeldet() {
        modell {
            val speicher = app.behaelter.speicher(sammlung)
            val aufnahme = speicher.beginne("regalfoto", Standort("K03", "B2"))
            speicher.fuegeHinzu(aufnahme, Umgebung.bildOhneServer())
            speicher.schliesse(aufnahme)
            val zeile = db.zugriff().aufnahme(aufnahme)!!
            db.zugriff().aendere(zeile.copy(endgueltig = true, grund = "zu_gross"))
        }
        zeige("1 Aufnahme braucht dich")
        regel.onNodeWithText("Wartet: 1 Aufnahme", substring = true).assertDoesNotExist()
    }

    /** P10: Zu einem gescheiterten Foto steht, wo es war, und es lässt sich nachholen. */
    @Test
    fun gescheitertesFotoNenntDenStandortUndLaesstSichNachholen() {
        var aufnahme = ""
        val modell = modell {
            val speicher = app.behaelter.speicher(sammlung)
            aufnahme = speicher.beginne("regalfoto", Standort("K07", "B4"))
            speicher.fuegeHinzu(aufnahme, Umgebung.bildOhneServer())
            speicher.schliesse(aufnahme)
            val bild = db.zugriff().bilder(aufnahme).single().id
            eintrag(
                "foto", 1,
                """{"aufnahme":"$aufnahme","bild":"$bild","stand":"fehlgeschlagen","buecher":null,"meldung":null}""",
            )
        }
        regel.runOnUiThread { modell.oeffne(Seite.Posteingang) }
        zeige("Kasten K07 · Boden B4")
        regel.onNodeWithText("Nachholen").performClick()
        regel.waitForIdle()
        assertEquals(Seite.Regalfoto, modell.seite)
        assertEquals(Standort("K07", "B4"), modell.verbindung.standort)
    }

    private fun besonders(n: Int) = runBlocking {
        db.schreibeLang(
            Ablage.BESONDERE,
            """{"stand":null,"buecher":[{"exemplar":"${id(n)}","standort":{"kasten":"K03"},"autoren":[],
            "titel":null,"ruecken_bild":null,"gruende":[{"art_des_werts":"erstausgabe","grund":"Erfunden",
            "beleg":"Erfunden","quelle":"regel","sicherheit":null}],"entscheidung":null,"entschieden":null,
            "notiz":null}]}""",
        )
    }

    private fun oeffneEntscheiden(modell: AppModell) {
        regel.runOnUiThread { modell.oeffne(Seite.Buch(id(1))) }
        zeige("Erfundenes Buch 1")
        vonHand { regel.onNodeWithText("Entscheiden").performScrollTo().performClick() }
    }

    /** P15: „Doch verkaufen" erst, wenn die Gründe des Servers geladen sind, auch mit eigener Vormerkung. */
    @Test
    fun dochVerkaufenErstMitGeladenenGruenden() {
        val modell = modell {
            buch(1)
            app.behaelter.speicher(sammlung)
                .gib(Eingabe.Vorgemerkt(exemplar = id(1), artDesWerts = "selten", grund = null))
        }
        oeffneEntscheiden(modell)
        regel.onNodeWithText("Doch verkaufen").assertIsNotEnabled()
    }

    @Test
    fun dochVerkaufenNenntAlleGruende() {
        val modell = modell {
            buch(1, vorgemerkt = true)
            besonders(1)
            app.behaelter.speicher(sammlung)
                .gib(Eingabe.Vorgemerkt(exemplar = id(1), artDesWerts = "selten", grund = null))
        }
        oeffneEntscheiden(modell)
        regel.onNodeWithText("Selten: eigene Vormerkung").assertExists()
        regel.onNodeWithText("Doch verkaufen").assertIsEnabled()
    }

    /** A13: Ein Buch an einen anderen Platz stellen. */
    @Test
    fun standortEinesBuchsLaesstSichAendern() {
        val modell = modell { buch(1) }
        regel.runOnUiThread { modell.oeffne(Seite.Buch(id(1))) }
        zeige("Erfundenes Buch 1")
        vonHand { regel.onNodeWithText("Standort ändern").performScrollTo().performClick() }
        vonHand { regel.onNodeWithText("Kasten, etwa K03").performTextReplacement("K09") }
        vonHand { regel.onNodeWithText("Übernehmen").performClick() }
        regel.mainClock.autoAdvance = true
        regel.waitUntil(5_000) {
            runBlocking { db.zugriff().ereignisse() }.any { it.art == "standort_geaendert" && "K09" in it.daten }
        }
    }

    /** T8: Der Status-Dialog graut aus, was der Server ablehnen würde. */
    @Test
    fun statusDialogSperrtBeiUnentschiedenenBuechern() {
        val modell = modell { buch(1, vorgemerkt = true) }
        regel.runOnUiThread { modell.oeffne(Seite.Buch(id(1))) }
        zeige("Erfundenes Buch 1")
        regel.onNodeWithText("Status").performScrollTo().performClick()
        for (gesperrt in listOf("Verkaufen", "Spenden", "Antiquariat", "Abgegeben")) {
            regel.onNodeWithText(gesperrt).assertIsNotEnabled()
        }
    }

    /** T17 */
    @Test
    fun abweichendeUhrWirdGemeldet() {
        modell { db.zugriff().schreibe(AblageZeile(Ablage.UHR_ABWEICHUNG, "3600000")) }
        zeige("Die Uhr des Handys weicht von der des Servers ab.")
    }

    /** R1: Der Knopf beginnt den nächsten Boden, die Anzeige zählt mit. */
    @Test
    fun naechsterBodenImGanzenKasten() {
        var aufnahme = ""
        val modell = modell {
            val speicher = app.behaelter.speicher(sammlung)
            aufnahme = speicher.beginne("kasten", Standort("K03"))
            speicher.fuegeHinzu(aufnahme, Umgebung.bildOhneServer())
        }
        regel.runOnUiThread { modell.oeffne(Seite.Kasten) }
        zeige("Boden 1 · 1 Foto")
        regel.onNodeWithText("Von oben nach unten, je Foto ein Boden.").assertExists()
        regel.onNodeWithText("Nächster Boden").performScrollTo().performClick()
        zeige("Boden 2 · 0 Fotos")
        regel.onNodeWithText("Nächster Boden").assertIsNotEnabled()
    }
}
