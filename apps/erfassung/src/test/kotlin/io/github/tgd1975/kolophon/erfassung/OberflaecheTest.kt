package io.github.tgd1975.kolophon.erfassung

import kotlin.coroutines.resume
import kotlinx.coroutines.suspendCancellableCoroutine
import kotlinx.coroutines.CancellableContinuation
import java.time.Duration
import org.junit.Assert.assertNotEquals
import androidx.compose.ui.test.onLast
import android.Manifest
import android.app.Application
import android.content.ClipboardManager
import android.content.Context
import android.content.Intent
import android.os.Looper
import androidx.compose.ui.test.assertIsDisplayed
import androidx.compose.ui.test.assertIsEnabled
import androidx.compose.ui.test.assertIsNotEnabled
import androidx.compose.ui.test.hasContentDescription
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
import io.github.tgd1975.kolophon.erfassung.daten.AufnahmeZeile
import io.github.tgd1975.kolophon.erfassung.daten.EintragZeile
import io.github.tgd1975.kolophon.erfassung.daten.Quelle
import io.github.tgd1975.kolophon.erfassung.daten.schreibeLang
import io.github.tgd1975.kolophon.erfassung.ui.AppModell
import io.github.tgd1975.kolophon.erfassung.ui.Rahmen
import io.github.tgd1975.kolophon.erfassung.ui.Seite
import io.github.tgd1975.kolophon.erfassung.ui.StandortScan
import io.github.tgd1975.kolophon.kamera.Kamerabild
import kotlinx.coroutines.CompletableDeferred
import kotlinx.coroutines.runBlocking
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertNull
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
        waehle("Weiter mit diesem Buch")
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
        zeige("1 Aufnahme wartet auf dich")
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

    /** G12: Zahl, Kopieren und Teilen einer Liste sind ohne das Buch, dessen Nachfoto noch wartet. */
    @Test
    fun eineListeZaehltKopiertUndTeiltOhneDasBuchMitWartendemNachfoto() {
        val eintraege = listOf(1 to "9783000000010", 2 to "9783000000027").joinToString(",") { (n, isbn) ->
            """{"exemplar":"${id(n)}","isbn":"$isbn","titel":null,"standort":{"kasten":"K03"},"paket":null}"""
        }
        val modell = modell {
            db.schreibeLang(
                Ablage.LISTEN, """{"stand":null,"listen":[{"liste":1,"weg":"verkaufen","eintraege":[$eintraege]}]}""",
            )
            val speicher = app.behaelter.speicher(sammlung)
            val aufnahme = speicher.beginne("buch", Standort("K03"), exemplar = id(1))
            speicher.fuegeHinzu(aufnahme, Umgebung.bildOhneServer(), "vorderseite")
            speicher.schliesse(aufnahme)
        }
        regel.runOnUiThread { modell.oeffne(Seite.Verkauf) }
        zeige("ISBN-Listen")
        regel.onNodeWithText("ISBN-Listen").performClick()
        zeige("· 1 ISBN")
        regel.onNodeWithText("Kopieren").performClick()
        regel.waitForIdle()
        val ablage = app.getSystemService(ClipboardManager::class.java)
        assertEquals("9783000000027", ablage.primaryClip!!.getItemAt(0).text.toString())
        regel.onNodeWithText("Teilen").performClick()
        regel.waitForIdle()
        val wahl = shadowOf(app as Application).nextStartedActivity
        @Suppress("DEPRECATION")
        val senden = wahl.getParcelableExtra<Intent>(Intent.EXTRA_INTENT)!!
        assertEquals("9783000000027", senden.getStringExtra(Intent.EXTRA_TEXT))
    }

    private val nachfotoOffen =
        "Nachfoto noch nicht verarbeitet: Bis dahin steht das Buch in keiner Liste und keinem Paket."

    /** Die Buchseite sagt, warum das Buch gerade fehlt. */
    @Test
    fun dieBuchseiteNenntEinNachfotoDasNochNichtVerarbeitetIst() {
        val modell = modell {
            buch(1)
            buch(2)
            val speicher = app.behaelter.speicher(sammlung)
            val aufnahme = speicher.beginne("buch", Standort("K03"), exemplar = id(1))
            speicher.fuegeHinzu(aufnahme, Umgebung.bildOhneServer(), "vorderseite")
            speicher.schliesse(aufnahme)
        }
        regel.runOnUiThread { modell.oeffne(Seite.Buch(id(1))) }
        zeige("Erfundenes Buch 1")
        zeige(nachfotoOffen)
        regel.runOnUiThread { modell.oeffne(Seite.Buch(id(2))) }
        zeige("Erfundenes Buch 2")
        regel.onNodeWithText(nachfotoOffen).assertDoesNotExist()
    }

    private fun ausgabe(n: Int, jahr: Int, mehr: String) =
        """{"ausgabe":"${id(700 + n)}","quelle":"dnb","katalognummer":null,"autoren":["Aurelia Fantasius"],
        "titel":"Die Gezeiten","verlag":"Muster Verlag","auflage":null,"erscheinungsjahr":$jahr,
        "isbn":"978000000000$n","sprache":"de","begruendung":null$mehr}"""

    private fun unsicher(n: Int, mehr: Boolean, vararg ausgaben: String, gewaehlt: String = "null") = eintrag(
        "buch", n,
        """{"exemplar":"${id(n)}","aufnahme":null,"standort":{"kasten":"K03"},"erkennung":"unsicher",
        "bestaetigt":false,"autor":null,"titel":"Erfundenes Buch $n","verlag":null,"sprache":null,"schrift":null,
        "ausgabe":$gewaehlt,"vorschlaege":[${ausgaben.joinToString()}],"mehr_ausgaben":$mehr,"vorgemerkt":false,
        "ruecken_bild":null}""",
    )

    private val mehrSatz = "Der Katalog hat noch mehr Treffer. Deine Ausgabe ist vielleicht nicht dabei."

    /** Issue 41: Woran man die eigene Ausgabe erkennt, und dass sie fehlen kann. */
    @Test
    fun ausgabenZeigenWasSieUnterscheidet() {
        val erste = ausgabe(1, 2009, ""","einband":"gebunden","seiten":320,"hoehe_cm":21""")
        val zweite = ausgabe(2, 2011, ""","einband":"broschiert","seiten":384,"hoehe_cm":21""")
        // Die gewählte Ausgabe steht auch unter den Vorschlägen
        val modell = modell { unsicher(1, true, erste, zweite, gewaehlt = erste) }
        regel.runOnUiThread { modell.oeffne(Seite.Buch(id(1))) }
        zeige("2009 · Muster Verlag · gebunden · 320 Seiten")
        // Merkmale und ISBN gehören zur selben Ausgabe
        regel.onNode(hasText("2009 · Muster Verlag · gebunden · 320 Seiten") and hasText("ISBN 9780000000001"))
            .assertExists()
        regel.onNode(hasText("2011 · Muster Verlag · broschiert · 384 Seiten") and hasText("ISBN 9780000000002"))
            .assertExists()
        zeige(mehrSatz)
        zeige("Quelle: Deutsche Nationalbibliothek")
        // Vorgelesen wird ohne die Punkte dazwischen
        regel.onNode(hasContentDescription("2009, Muster Verlag, gebunden, 320 Seiten")).assertExists()
        // Was alle gemeinsam haben, steht nicht bei jeder Ausgabe, nur einmal im Kopf der Seite
        assertEquals(1, regel.onAllNodes(hasText("Die Gezeiten")).fetchSemanticsNodes().size)
        assertEquals(1, regel.onAllNodes(hasText("Aurelia Fantasius")).fetchSemanticsNodes().size)
        assertEquals(2, regel.onAllNodes(hasText("Bestätigen")).fetchSemanticsNodes().size)
        regel.onAllNodes(hasText("Bestätigen"))[1].performScrollTo().performClick()
        regel.waitUntil(5_000) {
            runBlocking { db.zugriff().ereignisse() }.any { it.art == "ausgabe_bestaetigt" && id(702) in it.daten }
        }
    }

    @Test
    fun beiEinerAusgabeBleibtDieKarteUndDerSatzNurWennErZutrifft() {
        val modell = modell {
            unsicher(1, false, ausgabe(1, 2009, ""","einband":"gebunden","seiten":320,"hoehe_cm":18.5"""))
        }
        regel.runOnUiThread { modell.oeffne(Seite.Buch(id(1))) }
        zeige("Muster Verlag · 2009 · gebunden · 320 Seiten · 18,5 cm · 9780000000001 · Deutsch · " +
            "Deutsche Nationalbibliothek")
        zeige("Die Gezeiten")
        regel.onNodeWithText(mehrSatz).assertDoesNotExist()
    }

    /** Sicher erkannt, aber nicht bestätigt: Die eine Ausgabe steht zur Wahl, der Satz dabei. */
    @Test
    fun auchBeiEinemSicherenBuchStehtDerSatz() {
        val modell = modell {
            eintrag(
                "buch", 1,
                """{"exemplar":"${id(1)}","aufnahme":null,"standort":{"kasten":"K03"},"erkennung":"sicher",
                "bestaetigt":false,"autor":null,"titel":"Erfundenes Buch 1","verlag":null,"sprache":null,
                "schrift":null,"ausgabe":${ausgabe(1, 2009, "")},"vorschlaege":[],"mehr_ausgaben":true,
                "vorgemerkt":false,"ruecken_bild":null}""",
            )
        }
        regel.runOnUiThread { modell.oeffne(Seite.Buch(id(1))) }
        zeige("Ausgaben zur Wahl")
        zeige(mehrSatz)
        zeige("Bestätigen")
    }

    /** Issue 71: Sicher gelesen, aber keine Ausgabe bestimmt. Das sagen Buchseite und Liste. */
    @Test
    fun beiOffenerAusgabeStehtDasStattSicherErkannt() {
        val modell = modell {
            eintrag(
                "buch", 1,
                """{"exemplar":"${id(1)}","aufnahme":null,"standort":{"kasten":"K03"},"erkennung":"sicher",
                "bestaetigt":false,"autor":null,"titel":"Erfundenes Buch 1","verlag":null,"sprache":null,
                "schrift":null,"ausgabe":null,"vorschlaege":[${ausgabe(1, 2009, "")},${ausgabe(2, 2011, "")}],
                "vorgemerkt":false,"ruecken_bild":null}""",
            )
        }
        regel.runOnUiThread { modell.oeffne(Seite.Buch(id(1))) }
        zeige("Ausgabe offen")
        regel.onNodeWithText("Sicher erkannt").assertDoesNotExist()
        regel.runOnUiThread { modell.oeffne(Seite.Posteingang) }
        zeige("Offene Fragen")
        zeige("Ausgabe offen")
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

    private fun speicher() = app.behaelter.speicher(sammlung)

    /** Ein Kasten mit einem Foto je Eintrag; true: mit diesem Foto beginnt ein Boden. */
    private suspend fun kasten(vararg beginnt: Boolean): Pair<String, List<String>> {
        val speicher = speicher()
        val aufnahme = speicher.beginne("kasten", Standort("K03"))
        val bilder = beginnt.map { wechsel ->
            speicher.fuegeHinzu(aufnahme, Umgebung.bildOhneServer()).also {
                if (wechsel) db.zugriff().schreibe(AblageZeile(Ablage.BODEN + it, aufnahme))
            }
        }
        return aufnahme to bilder
    }

    private fun oeffneKasten(modell: AppModell) {
        regel.runOnUiThread { modell.oeffne(Seite.Kasten) }
        zeige("Kasten K03 ·")
    }

    /** Ein Rohbild, das liegen bleibt: Die Datenbank kennt die Grenzen nicht, und es ist kein Bild. */
    private suspend fun rohbildLiegt(art: String = "kasten"): String {
        val rohbilder = app.behaelter.rohbilder(sammlung)
        val ziel = speicher().zuletztBegonnene(rohbilder, art, Standort("K03"), null)
        return speicher().merkeRohbild(
            rohbilder, "kein Bild".toByteArray(), 0, art, Standort("K03"), null, null, ziel,
        )
    }

    /** R1, A-43: Der Knopf beginnt den nächsten Boden, die Anzeige zählt mit, ein Hinweis erklärt es. */
    @Test
    fun naechsterBodenImGanzenKasten() {
        val modell = modell { kasten(false) }
        oeffneKasten(modell)
        zeige("Boden 1 · 1 Foto")
        regel.onNodeWithText(
            "Von oben nach unten, Boden für Boden. Auf jedem Foto nur ein Boden, die Fotos überlappen sich.",
        ).assertExists()
        regel.onNodeWithText("Nächster Boden").performScrollTo().performClick()
        zeige("Boden 2 · 0 Fotos")
        regel.onNodeWithText("Nächster Boden").assertDoesNotExist()
        // A-42
        regel.onNodeWithText("Zurücknehmen").performScrollTo().performClick()
        zeige("Boden 1 · 1 Foto")
        regel.onNodeWithText("Nächster Boden").assertIsEnabled()
    }

    /** N1, N4: Solange ein Foto nicht eingetragen ist, weder nächster Boden noch Abschluss. */
    @Test
    fun einOffenesRohbildSperrtBodenUndAbschluss() {
        var aufnahme = ""
        val modell = modell {
            aufnahme = kasten(false).first
            rohbildLiegt()
        }
        oeffneKasten(modell)
        zeige("Ein Foto ist noch nicht eingetragen.")
        regel.onNodeWithText("Nächster Boden").assertIsNotEnabled()
        regel.onNodeWithText("Kasten abschließen").assertIsNotEnabled()
        regel.runOnUiThread { modell.schliesse(aufnahme) {} }
        shadowOf(Looper.getMainLooper()).idle()
        Thread.sleep(500)
        assertEquals(null, runBlocking { db.zugriff().aufnahme(aufnahme) }!!.abgeschlossen)
    }

    /** N1: Auch während die Kamera noch auslöst. */
    @Test
    fun waehrendDesAusloesensIstDerNaechsteBodenGesperrt() {
        val modell = modell { kasten(false) }
        oeffneKasten(modell)
        zeige("Boden 1 · 1 Foto")
        regel.onNodeWithText("Nächster Boden").assertIsEnabled()
        val kamera = CompletableDeferred<Kamerabild>()
        regel.runOnUiThread { modell.nimmAuf({ kamera.await() }, "kasten") {} }
        regel.waitForIdle()
        regel.onNodeWithText("Nächster Boden").assertIsNotEnabled()
    }

    /** N2 */
    private fun ohneFoto(welches: Int, vararg beginnt: Boolean) {
        val modell = modell {
            val (aufnahme, bilder) = kasten(*beginnt)
            speicher().schliesse(aufnahme)
            db.zugriff().aendere(db.zugriff().aufnahme(aufnahme)!!.copy(endgueltig = true, grund = "zu_gross"))
            db.zugriff().schreibe(AblageZeile(Ablage.ABGELEHNTES_BILD + aufnahme, bilder[welches]))
        }
        regel.runOnUiThread { modell.oeffne(Seite.Warteschlange) }
        zeige("Ohne dieses Foto abschließen")
        regel.onNodeWithText("Ohne dieses Foto abschließen").performScrollTo().performClick()
        regel.onNodeWithText("Das Foto wird vom Handy gelöscht", substring = true).assertExists()
    }

    private val bodenFehlt =
        "Damit fehlt ein Boden, die Böden darunter rücken auf. Besser den Kasten neu aufnehmen."

    @Test
    fun weglassenDesEinzigenFotosEinesBodensWarnt() {
        ohneFoto(0, false, true, false)
        regel.onNodeWithText(bodenFehlt).assertExists()
    }

    @Test
    fun weglassenEinesVonZweiFotosEinesBodensWarntNicht() {
        ohneFoto(2, false, true, false)
        regel.onNodeWithText(bodenFehlt).assertDoesNotExist()
    }

    /** SN1 */
    @Test
    fun einNichtLesbaresFotoWirdGezeigtUndBewusstVerworfen() {
        val dateien = app.behaelter.dateien(sammlung)
        val modell = modell {
            dateien.schreibe(dateien.rohbild("kaputt"), "foto".toByteArray())
            dateien.schreibe(dateien.auftrag("kaputt"), "{halb".toByteArray())
        }
        zeige("1 Foto lässt sich nicht lesen")
        regel.runOnUiThread { modell.oeffne(Seite.Warteschlange) }
        zeige("Dieses Foto lässt sich nicht lesen.")
        regel.onNodeWithText("Verwerfen").performScrollTo().performClick()
        regel.onNodeWithText("Foto verwerfen?").assertExists()
        regel.onAllNodes(hasText("Verwerfen"))[1].performClick()
        regel.waitUntil(5_000) { !dateien.rohbild("kaputt").exists() }
    }

    /** „Noch offen: 1 Foto“ führt nicht ins Leere. */
    @Test
    fun dieWarteschlangeNenntFotosDieNochEingetragenWerden() {
        val modell = modell { rohbildLiegt() }
        zeige("Noch offen: 1 Foto")
        regel.runOnUiThread { modell.oeffne(Seite.Warteschlange) }
        zeige("Fotos, die noch eingetragen werden: 1")
    }

    /** TN6: Ein Etikett einer anderen Sammlung setzt den Standort erst mit Zustimmung. */
    @Test
    fun fremdesEtikettNurMitZustimmung() {
        // Ohne das Recht käme statt der Vorschau die Bitte darum.
        shadowOf(app as Application).grantPermissions(Manifest.permission.CAMERA)
        var lies: (String) -> Unit = {}
        val modell = AppModell(app)
        regel.setContent { StandortScan(modell) { beiCode, _ -> lies = beiCode } }
        val vorher = Standort("K03", "B2")
        regel.runOnIdle { lies("andere-probe/K07/B1") }
        regel.onNodeWithText("Andere Sammlung").assertExists()
        assertEquals(vorher, modell.verbindung.standort)
        regel.onNodeWithText("Abbrechen").performClick()
        regel.runOnIdle { lies("andere-probe/K07/B1") }
        assertEquals(vorher, modell.verbindung.standort)
        regel.runOnIdle { lies("andere-probe/K08/B1") }
        regel.onNodeWithText("Trotzdem verwenden").performClick()
        regel.waitForIdle()
        assertEquals(Standort("K08", "B1"), modell.verbindung.standort)
    }

    /** TN7 */
    @Test
    fun verwerfenDesKastensWarntVorVerlorenerVormerkung() {
        val modell = modell {
            val (_, bilder) = kasten(false)
            db.zugriff().schreibe(AblageZeile(Ablage.MARKIERT + bilder.single(), ""))
        }
        oeffneKasten(modell)
        regel.onNodeWithText("Verwerfen").performScrollTo().performClick()
        regel.onNodeWithText("In einem dieser Fotos ist ein Buch vorgemerkt.", substring = true).assertExists()
    }

    /** TN9 */
    @Test
    fun einPaketZeigtSeineBuecher() {
        val modell = modell {
            buch(1)
            speicher().gib(Eingabe.PaketZugeordnet(id(1), "P1"))
        }
        regel.runOnUiThread { modell.oeffne(Seite.Verkauf) }
        zeige("Pakete")
        regel.onNodeWithText("Pakete").performClick()
        zeige("Paket P1")
        regel.onNodeWithText("Erfundenes Buch 1").assertExists()
    }

    private fun warte() = repeat(3) {
        shadowOf(Looper.getMainLooper()).idle()
        Thread.sleep(200)
    }

    private fun zeile(aufnahme: String) = runBlocking { db.zugriff().aufnahme(aufnahme) }

    /** B1: Während die Kamera auslöst, bleibt die Aufnahme, wie sie ist: auf der Seite und im Modell. */
    private fun waehrendDesAusloesensBleibtDieAufnahme(
        seite: Seite,
        art: String,
        abschluss: String,
        vorbereitet: suspend () -> String,
    ) {
        var aufnahme = ""
        val modell = modell { aufnahme = vorbereitet() }
        regel.runOnUiThread { modell.oeffne(seite) }
        if (seite is Seite.Einzelbuch) waehle("Weiter mit diesem Buch")
        zeige(abschluss)
        regel.onNodeWithText(abschluss).assertIsEnabled()
        regel.onNodeWithText("Verwerfen").assertIsEnabled()
        val kamera = CompletableDeferred<Kamerabild>()
        regel.runOnUiThread { modell.nimmAuf({ kamera.await() }, art) {} }
        regel.waitForIdle()
        regel.onNodeWithText(abschluss).assertIsNotEnabled()
        regel.onNodeWithText("Verwerfen").assertIsNotEnabled()
        regel.runOnUiThread { modell.schliesse(aufnahme) {} }
        warte()
        assertNull("nicht abgeschlossen", zeile(aufnahme)!!.abgeschlossen)
        regel.runOnUiThread { modell.verwerfe(aufnahme) }
        warte()
        assertNotNull("nicht verworfen", zeile(aufnahme))
        kamera.completeExceptionally(IllegalStateException())
    }

    @Test
    fun waehrendDesAusloesensBleibtDerKasten() =
        waehrendDesAusloesensBleibtDieAufnahme(Seite.Kasten, "kasten", "Kasten abschließen") { kasten(false).first }

    private suspend fun buchMitVorderseite(): String {
        val speicher = speicher()
        val aufnahme = speicher.beginne("buch", Standort("K03", "B2"))
        speicher.fuegeHinzu(aufnahme, Umgebung.bildOhneServer(), "vorderseite")
        return aufnahme
    }

    @Test
    fun waehrendDesAusloesensBleibtDasBuch() =
        waehrendDesAusloesensBleibtDieAufnahme(Seite.Einzelbuch(null), "buch", "Buch fertig") { buchMitVorderseite() }

    /** B1: Ein Auslösen gleich nach dem Abschluss oder Verwerfen wartet, bis das gespeichert ist. */
    private fun ausloesenWartet(danachGilt: (AufnahmeZeile?) -> Boolean, tun: AppModell.(String) -> Unit) {
        var aufnahme = ""
        val modell = modell { aufnahme = buchMitVorderseite() }
        regel.runOnUiThread { modell.oeffne(Seite.Einzelbuch(null)) }
        waehle("Weiter mit diesem Buch")
        zeige("Buch fertig")
        var gesehen: Boolean? = null
        regel.runOnUiThread {
            modell.tun(aufnahme)
            modell.nimmAuf({
                gesehen = danachGilt(db.zugriff().aufnahme(aufnahme))
                error("keine Kamera")
            }, "buch") {}
        }
        regel.waitUntil(5_000) {
            shadowOf(Looper.getMainLooper()).idle()
            gesehen != null
        }
        assertEquals(true, gesehen)
    }

    @Test
    fun ausloesenNachDemVerwerfenWartetDarauf() = ausloesenWartet({ it == null }) { verwerfe(it) }

    /**
     * D3: Nach dem Abschließen steht der Knopf noch einen Augenblick da. Ein Tipp löst dann nicht mehr
     * aus, sonst entstünde eine eigene Aufnahme mit einem Foto.
     */
    private fun loestNichtAus(
        seite: Seite,
        art: String,
        abschluss: String,
        vorbereitet: suspend () -> String,
        tun: AppModell.(String) -> Unit,
    ) {
        var aufnahme = ""
        val modell = modell { aufnahme = vorbereitet() }
        regel.runOnUiThread { modell.oeffne(seite) }
        if (seite is Seite.Einzelbuch) waehle("Weiter mit diesem Buch")
        zeige(abschluss)
        var ausgeloest = false
        var gelungen: Boolean? = null
        regel.runOnUiThread {
            modell.tun(aufnahme)
            modell.nimmAuf({
                ausgeloest = true
                Kamerabild("kein Bild".toByteArray(), 0)
            }, art) { gelungen = it }
        }
        regel.waitUntil(5_000) {
            shadowOf(Looper.getMainLooper()).idle()
            gelungen != null
        }
        assertEquals(false, ausgeloest)
        assertEquals(false, gelungen)
        assertEquals(emptyList<Any>(), rohbilder())
        zeige("Das Foto ist nicht gelungen. Bitte noch einmal.")
    }

    @Test
    fun ausloesenNachDemBuchfertigLoestNichtAus() = loestNichtAus(
        Seite.Einzelbuch(null), "buch", "Buch fertig", { buchMitVorderseite() },
    ) { schliesse(it) {} }

    @Test
    fun ausloesenNachDemKastenabschlussLoestNichtAus() = loestNichtAus(
        Seite.Kasten, "kasten", "Kasten abschließen", { kasten(false).first },
    ) { schliesse(it) { zurueck() } }

    @Test
    fun einTippAufDieSchonGeschlosseneSeiteLoestNichtAus() = loestNichtAus(
        Seite.Kasten, "kasten", "Kasten abschließen", { kasten(false).first },
    ) { zurueck() }

    /** B1: Bricht die Kamera ab, weil man die Seite verlassen hat, erfährt man es dort, wo man ist. */
    @Test
    fun eineBeimVerlassenAbgebrocheneAufnahmeWirdGemeldet() {
        val modell = modell()
        regel.runOnUiThread { modell.oeffne(Seite.Regalfoto) }
        regel.waitForIdle()
        val kamera = CompletableDeferred<Kamerabild>()
        regel.runOnUiThread { modell.nimmAuf({ kamera.await() }, "regalfoto") {} }
        regel.runOnUiThread { modell.zurueck() }
        regel.waitForIdle()
        regel.runOnUiThread { kamera.completeExceptionally(IllegalStateException("Kamera zu")) }
        zeige("Das Foto ist nicht gelungen. Bitte noch einmal.")
        regel.runOnUiThread { modell.oeffne(Seite.Warteschlange) }
        regel.waitForIdle()
        regel.onNodeWithText("Das Foto ist nicht gelungen. Bitte noch einmal.").assertDoesNotExist()
    }

    /** B3: Ein wartendes Foto von K03 hält den Abschluss von K04 nicht auf. */
    @Test
    fun einWartendesFotoEinesAnderenKastensSperrtNicht() {
        var k04 = ""
        app.getSharedPreferences("einstellungen", Context.MODE_PRIVATE).edit()
            .putString("standort", VertragJson.encodeToString(Standort.serializer(), Standort("K04")))
            .commit()
        val modell = modell {
            rohbildLiegt()
            val speicher = speicher()
            k04 = speicher.beginne("kasten", Standort("K04"))
            speicher.fuegeHinzu(k04, Umgebung.bildOhneServer())
        }
        regel.runOnUiThread { modell.oeffne(Seite.Kasten) }
        zeige("Kasten K04 · 1 Foto")
        regel.onNodeWithText("noch nicht eingetragen", substring = true).assertDoesNotExist()
        regel.onNodeWithText("Kasten abschließen").assertIsEnabled()
        regel.runOnUiThread { modell.schliesse(k04) {} }
        regel.waitUntil(5_000) {
            shadowOf(Looper.getMainLooper()).idle()
            zeile(k04)!!.abgeschlossen != null
        }
    }

    /** Wartende Rohbilder zählen zur Grenze je Aufnahme. */
    @Test
    fun wartendeFotosZaehlenZurGrenze() {
        modell {
            db.schreibeLang(
                Ablage.INFO,
                """{"backend":"lokal","version":"0.1.0","api":"v1","mindestversion_app":"0.1.0","faehigkeiten":[],
                "sammlung":{"kennung":"$sammlung","name":"$NAME","zweck":"aufloesen"},"stand":null,
                "datenbestand":"00000000-0000-4000-8000-0000000000d1","letzte_aenderung":0,"letzte_rueckmeldung":0,
                "grenzen":{"bild_bytes":5000000,"bild_pixel":16000000,"bilder_je_aufnahme":2,"json_bytes":1000000}}""",
            )
            kasten(false)
            rohbildLiegt()
        }.let(::oeffneKasten)
        zeige("Mehr als 2 Fotos")
        regel.onNodeWithText("Foto aufnehmen").assertIsNotEnabled()
    }

    private fun rohbilder() = app.behaelter.rohbilder(sammlung).liste()

    /** Fotografiert auf der offenen Seite; das Rohbild bleibt liegen. Liefert seine Aufnahme. */
    private fun AppModell.fotografiere(art: String, seite: String? = null): String {
        val vorher = rohbilder().map { it.bild }.toSet()
        regel.runOnUiThread { nimmAuf({ Kamerabild("kein Bild".toByteArray(), 0) }, art, seite) {} }
        regel.waitUntil(5_000) {
            shadowOf(Looper.getMainLooper()).idle()
            rohbilder().any { it.bild !in vorher }
        }
        return rohbilder().single { it.bild !in vorher }.auftrag!!.aufnahme
    }

    private suspend fun haengendeVorderseite(): String {
        speicher().merkeRohbild(
            app.behaelter.rohbilder(sammlung), "kein Bild".toByteArray(), 0, "buch", Standort("K03", "B2"),
            "vorderseite", null,
        )
        return rohbilder().single().auftrag!!.aufnahme
    }

    private fun oeffneEinzelbuch(modell: AppModell) {
        regel.runOnUiThread { modell.oeffne(Seite.Einzelbuch(null)) }
    }

    private fun waehle(knopf: String) {
        zeige("Dieses Buch ist noch offen.")
        regel.onNodeWithText(knopf).performScrollTo().performClick()
    }

    /** C2: Ein Buch, von dem nur ein wartendes Foto da ist, nimmt das nächste Buch nicht auf. */
    @Test
    fun nebenEinemHaengendenBuchBeginntEinNeues() {
        var a = ""
        val modell = modell { a = haengendeVorderseite() }
        oeffneEinzelbuch(modell)
        zeige("Dieses Buch ist noch offen.")
        regel.onNodeWithText("Vorderseite aufnehmen").assertDoesNotExist()
        waehle("Neues Buch")
        zeige("Vorderseite aufnehmen")
        val vorne = modell.fotografiere("buch", "vorderseite")
        val hinten = modell.fotografiere("buch", "rueckseite")
        assertNotEquals(a, vorne)
        assertEquals("zwei schnelle Fotos gehören zusammen", vorne, hinten)
    }

    @Test
    fun weiterMitDemOffenenBuch() {
        var a = ""
        val modell = modell { a = buchMitVorderseite() }
        oeffneEinzelbuch(modell)
        waehle("Weiter mit diesem Buch")
        zeige("Buch fertig")
        assertEquals(a, modell.fotografiere("buch", "rueckseite"))
    }

    /** Die Wahl gilt, solange die Seite offen ist; neu geöffnet, wird wieder gefragt. */
    @Test
    fun dieWahlGiltSolangeDieSeiteOffenIst() {
        val modell = modell { buchMitVorderseite() }
        oeffneEinzelbuch(modell)
        waehle("Neues Buch")
        zeige("Vorderseite aufnehmen")
        val b = modell.fotografiere("buch", "vorderseite")
        regel.runOnUiThread { modell.oeffne(Seite.Warteschlange) }
        regel.waitForIdle()
        regel.runOnUiThread { modell.zurueck() }
        zeige("Vorderseite aufnehmen")
        regel.onNodeWithText("Dieses Buch ist noch offen.").assertDoesNotExist()
        assertEquals(b, modell.fotografiere("buch", "rueckseite"))
        regel.runOnUiThread { modell.zurueck() }
        regel.waitForIdle()
        oeffneEinzelbuch(modell)
        zeige("Dieses Buch ist noch offen.")
    }

    /** Ein liegengelassenes Buch lässt sich aus der Warteschlange fertigstellen. */
    @Test
    fun einOffenesBuchLaesstSichInDerWarteschlangeFertigstellen() {
        var a = ""
        val modell = modell { a = buchMitVorderseite() }
        regel.runOnUiThread { modell.oeffne(Seite.Warteschlange) }
        zeige("Angefangen: Einzelnes Buch")
        regel.onNodeWithText("Fertigstellen").performScrollTo().performClick()
        zeige("Buch fertig")
        regel.onNodeWithText("Dieses Buch ist noch offen.").assertDoesNotExist()
        regel.onNodeWithText("Buch fertig").performScrollTo().performClick()
        regel.waitUntil(5_000) {
            shadowOf(Looper.getMainLooper()).idle()
            zeile(a)!!.abgeschlossen != null
        }
    }

    /** Steht die Seite noch, wenn ihr Buch abgeschlossen ist, wählt sie es nicht immer wieder. */
    @Test
    fun einAbgeschlossenesBuchWaehltDieSeiteNichtWieder() {
        var a = ""
        val modell = modell {
            a = buchMitVorderseite()
            speicher().schliesse(a)
        }
        val hier = Seite.Einzelbuch(null, a)
        regel.runOnUiThread { modell.oeffne(hier) }
        regel.waitUntil(5_000) {
            shadowOf(Looper.getMainLooper()).idle()
            modell.ziel(hier).let { it != null && it != a }
        }
    }

    @Test
    fun nachDemVerwerfenIstDasNaechsteFotoEinNeuesBuch() {
        var a = ""
        val modell = modell { a = buchMitVorderseite() }
        oeffneEinzelbuch(modell)
        waehle("Weiter mit diesem Buch")
        zeige("Buch fertig")
        regel.onNodeWithText("Verwerfen").performScrollTo().performClick()
        zeige("Buch verwerfen?")
        regel.onAllNodes(hasText("Verwerfen")).onLast().performClick()
        regel.waitUntil(5_000) {
            shadowOf(Looper.getMainLooper()).idle()
            zeile(a) == null
        }
        assertNotEquals(a, modell.fotografiere("buch", "vorderseite"))
    }

    /** G10: Was noch offen ist, ist nicht gesendet. */
    private fun startZeigt(offen: String?, vorbereitet: suspend () -> Unit) {
        modell(vorbereitet)
        regel.waitForIdle()
        if (offen == null) {
            zeige("Alles gesendet")
        } else {
            zeige(offen)
            regel.onNodeWithText("Alles gesendet").assertDoesNotExist()
        }
    }

    @Test
    fun beiEinemOffenenBuchIstNichtAllesGesendet() = startZeigt("Noch offen: 1 Buch") { buchMitVorderseite() }

    @Test
    fun beiEinemOffenenKastenIstNichtAllesGesendet() = startZeigt("Noch offen: 1 Kasten") { kasten(false) }

    @Test
    fun beiEinemWartendenFotoIstNichtAllesGesendet() =
        startZeigt("Noch offen: 1 Foto") { rohbildLiegt("regalfoto") }

    @Test
    fun ohneOffenesIstAllesGesendet() = startZeigt(null) {}

    @Test
    fun zweiSchnelleFotosImKastenGehoerenZusammen() {
        val modell = modell()
        oeffneKasten(modell)
        zeige("Kasten abschließen")
        assertEquals(modell.fotografiere("kasten"), modell.fotografiere("kasten"))
    }

    /** Meldet die Kamera nichts, ist nach dem Zeitlimit alles wieder frei; ein späteres Bild zählt nicht. */
    @Test
    fun eineKameraDieNichtAntwortetGibtNachDemZeitlimitAuf() {
        val modell = modell()
        regel.runOnUiThread { modell.oeffne(Seite.Regalfoto) }
        regel.waitForIdle()
        var antwort: CancellableContinuation<Kamerabild>? = null
        var gelungen: Boolean? = null
        regel.runOnUiThread {
            modell.nimmAuf({ suspendCancellableCoroutine { antwort = it } }, "regalfoto") { gelungen = it }
        }
        regel.runOnUiThread { shadowOf(Looper.getMainLooper()).idleFor(Duration.ofSeconds(60)) }
        assertEquals(false, modell.loestAus)
        assertEquals(false, gelungen)
        zeige("Das Foto ist nicht gelungen. Bitte noch einmal.")
        regel.runOnUiThread { antwort!!.resume(Kamerabild("zu spät".toByteArray(), 0)) }
        warte()
        assertEquals(emptyList<Any>(), rohbilder())
    }
}
