package io.github.tgd1975.kolophon.erfassung

import android.Manifest
import android.app.Application
import android.content.Context
import android.graphics.Bitmap
import android.os.Looper
import androidx.compose.runtime.Composable
import androidx.compose.runtime.CompositionLocalProvider
import androidx.compose.runtime.SideEffect
import androidx.compose.ui.test.hasText
import androidx.compose.ui.test.junit4.StateRestorationTester
import androidx.compose.ui.test.junit4.createComposeRule
import androidx.compose.ui.test.onFirst
import androidx.compose.ui.test.onLast
import androidx.compose.ui.test.onNodeWithText
import androidx.compose.ui.test.performClick
import androidx.compose.ui.test.performScrollTo
import androidx.test.core.app.ApplicationProvider
import io.github.tgd1975.kolophon.api.Sammlung
import io.github.tgd1975.kolophon.api.Standort
import io.github.tgd1975.kolophon.api.VertragJson
import io.github.tgd1975.kolophon.erfassung.abgleich.Ablage
import io.github.tgd1975.kolophon.erfassung.daten.schreibeLang
import io.github.tgd1975.kolophon.erfassung.ui.AppModell
import io.github.tgd1975.kolophon.erfassung.ui.LocalVorschau
import io.github.tgd1975.kolophon.erfassung.ui.Rahmen
import io.github.tgd1975.kolophon.erfassung.ui.Seite
import io.github.tgd1975.kolophon.kamera.Ausloeser
import io.github.tgd1975.kolophon.kamera.Codeart
import io.github.tgd1975.kolophon.kamera.Kamerabild
import kotlinx.coroutines.runBlocking
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNotEquals
import org.junit.Assert.assertNull
import org.junit.Before
import org.junit.Rule
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.RobolectricTestRunner
import org.robolectric.Shadows.shadowOf
import org.robolectric.annotation.Config
import org.robolectric.annotation.GraphicsMode
import java.io.ByteArrayOutputStream

private const val BARCODE = "9783000000010"

/** D1 und D2: Ein gelesener Barcode und die gewählte Buchseite gehören zu genau einem Buch. */
@RunWith(RobolectricTestRunner::class)
@GraphicsMode(GraphicsMode.Mode.NATIVE)
@Config(qualifiers = "w411dp-h891dp-xhdpi")
class BarcodeTest {
    @get:Rule val regel = createComposeRule()

    private val app: KolophonApp = ApplicationProvider.getApplicationContext<Application>() as KolophonApp

    private lateinit var modell: AppModell

    /** Dorthin meldet die Kamera gelesene Codes. */
    private var liesCode: (String) -> Unit = {}

    /** Diesen Code liest die Kamera, bevor die Seite ihre Aufnahme gewählt hat. */
    private var sofort: String? = null

    private val hier = Seite.Einzelbuch(null)

    private val vorschau: @Composable (Ausloeser?, Codeart?, (String) -> Unit, () -> Unit) -> Unit =
        { _, _, beiCode, _ ->
            SideEffect {
                liesCode = beiCode
                val code = sofort
                if (code != null && modell.ziel(modell.seiten.last()) == null) {
                    sofort = null
                    beiCode(code)
                }
            }
        }

    @Before
    fun richteEin() {
        val neu = Sammlung("barcode-${System.nanoTime()}", "Erfundene Sammlung", "aufloesen")
        app.getSharedPreferences("einstellungen", Context.MODE_PRIVATE).edit()
            .putString("sammlung", VertragJson.encodeToString(Sammlung.serializer(), neu))
            .putString("standort", VertragJson.encodeToString(Standort.serializer(), Standort("K03", "B2")))
            .commit()
        shadowOf(app as Application).grantPermissions(Manifest.permission.CAMERA)
        // Ohne die Grenzen des Servers trägt die App kein Foto ein.
        runBlocking {
            db.schreibeLang(
                Ablage.INFO,
                """{"backend":"lokal","version":"0.1.0","api":"v1","mindestversion_app":"0.1.0","faehigkeiten":[],
                "sammlung":{"kennung":"${neu.kennung}","name":"Erfundene Sammlung","zweck":"aufloesen"},
                "stand":null,"datenbestand":"00000000-0000-4000-8000-0000000000d1","letzte_aenderung":0,
                "letzte_rueckmeldung":0,"grenzen":{"bild_bytes":5000000,"bild_pixel":16000000,
                "bilder_je_aufnahme":20,"json_bytes":1000000}}""",
            )
        }
    }

    private val sammlung get() = app.behaelter.einstellungen.sammlung!!.kennung

    private val db get() = app.behaelter.datenbank(sammlung)

    private fun speicher() = app.behaelter.speicher(sammlung)

    private fun rohbilder() = app.behaelter.rohbilder(sammlung)

    private fun zeile(aufnahme: String) = runBlocking { db.zugriff().aufnahme(aufnahme) }

    private fun bilder(aufnahme: String) = runBlocking { db.zugriff().bilder(aufnahme) }

    @Composable
    private fun App() = CompositionLocalProvider(LocalVorschau provides vorschau) { Rahmen(modell) }

    private fun starte(vorher: suspend () -> Unit = {}) {
        runBlocking { vorher() }
        modell = AppModell(app)
        regel.setContent { App() }
    }

    private suspend fun buchMitVorderseite(): String {
        val aufnahme = speicher().beginne("buch", Standort("K03", "B2"))
        speicher().fuegeHinzu(aufnahme, Umgebung.bildOhneServer(), "vorderseite")
        return aufnahme
    }

    private fun warteBis(bedingung: () -> Boolean) = regel.waitUntil(5_000) {
        shadowOf(Looper.getMainLooper()).idle()
        bedingung()
    }

    private fun warte() = repeat(3) {
        regel.waitForIdle()
        shadowOf(Looper.getMainLooper()).idle()
        Thread.sleep(100)
    }

    private fun zeige(text: String) =
        warteBis { regel.onAllNodes(hasText(text, substring = true)).fetchSemanticsNodes().isNotEmpty() }

    private fun tippe(knopf: String) = regel.onNodeWithText(knopf).performScrollTo().performClick()

    private fun imUi(tun: AppModell.() -> Unit) {
        regel.runOnUiThread { modell.tun() }
        regel.waitForIdle()
    }

    private fun lies(code: String) {
        regel.runOnUiThread { liesCode(code) }
        regel.waitForIdle()
    }

    /** Buch A ist offen, seine Seite auch, und der Barcode ist gelesen und gespeichert. */
    private fun mitBarcodeBeiA(a: () -> String) {
        imUi { oeffne(hier) }
        zeige("Dieses Buch ist noch offen.")
        tippe("Weiter mit diesem Buch")
        zeige("Buch fertig")
        lies(BARCODE)
        warteBis { bilder(a()).single().barcode == BARCODE }
    }

    /** Fotografiert auf der wieder sichtbaren Seite das nächste Buch; es darf keinen Barcode erben. */
    private fun dasNaechsteBuchBleibtOhneBarcode(a: String) {
        zeige("Vorderseite aufnehmen")
        warteBis { modell.ziel(hier).let { it != null && it != a } }
        val b = modell.ziel(hier)!!
        val jpeg = ByteArrayOutputStream().also {
            Bitmap.createBitmap(64, 48, Bitmap.Config.ARGB_8888).compress(Bitmap.CompressFormat.JPEG, 90, it)
        }.toByteArray()
        imUi { nimmAuf({ Kamerabild(jpeg, 0) }, "buch", "vorderseite") {} }
        warteBis { bilder(b).isNotEmpty() }
        warte()
        assertNotEquals(a, b)
        assertNull(bilder(b).single().barcode)
        regel.onNodeWithText("Barcode: ins Bild halten").assertExists()
    }

    /** D1, Weg 1: über die Warteschlange fertiggestellt, während die erste Seite noch darunter liegt. */
    @Test
    fun derBarcodeEinesFertigenBuchsGehtNichtAufDasNaechste() {
        var a = ""
        starte { a = buchMitVorderseite() }
        mitBarcodeBeiA { a }
        runBlocking {
            speicher().merkeRohbild(
                rohbilder(), "kein Bild".toByteArray(), 0, "buch", Standort("K03", "B2"), "rueckseite", null, a,
            )
            repeat(BuildConfig.ROHBILD_VERSUCHE) { app.behaelter.verarbeiteRohbilder() }
        }
        zeige("Ein Foto lässt sich nicht lesen.")
        tippe("Zur Warteschlange")
        zeige("Fertigstellen")
        regel.onAllNodes(hasText("Verwerfen")).onFirst().performScrollTo().performClick()
        regel.waitForIdle()
        regel.onAllNodes(hasText("Verwerfen")).onLast().performClick()
        warteBis { rohbilder().liste().isEmpty() }
        tippe("Fertigstellen")
        zeige("Buch fertig")
        tippe("Buch fertig")
        warteBis { zeile(a)!!.abgeschlossen != null && modell.seite == Seite.Warteschlange }
        imUi { zurueck() }
        dasNaechsteBuchBleibtOhneBarcode(a)
    }

    /** D1, Weg 2: in der Warteschlange verworfen und zurück. */
    @Test
    fun dasVerworfeneBuchNimmtSeinenBarcodeMit() {
        var a = ""
        starte { a = buchMitVorderseite() }
        mitBarcodeBeiA { a }
        imUi { oeffne(Seite.Warteschlange) }
        zeige("Angefangen: Einzelnes Buch")
        tippe("Verwerfen")
        regel.waitForIdle()
        regel.onAllNodes(hasText("Verwerfen")).onLast().performClick()
        warteBis { zeile(a) == null }
        imUi { zurueck() }
        dasNaechsteBuchBleibtOhneBarcode(a)
    }

    /** Fotografiert ein Bild, das sich nicht lesen lässt, und verwirft es in der Warteschlange. */
    private fun unlesbaresFotoVerwerfen() {
        imUi { nimmAuf({ Kamerabild("kein Bild".toByteArray(), 0) }, "buch", "rueckseite") {} }
        warteBis { rohbilder().liste().isNotEmpty() }
        warte()
        runBlocking { repeat(BuildConfig.ROHBILD_VERSUCHE) { app.behaelter.verarbeiteRohbilder() } }
        zeige("Ein Foto lässt sich nicht lesen.")
        tippe("Zur Warteschlange")
        zeige("Dieses Foto lässt sich nicht lesen.")
        regel.onAllNodes(hasText("Verwerfen")).onFirst().performScrollTo().performClick()
        regel.waitForIdle()
        regel.onAllNodes(hasText("Verwerfen")).onLast().performClick()
        warteBis { rohbilder().liste().isEmpty() }
        warte()
        imUi { zurueck() }
    }

    /** G11: Vom Buch ist kein Foto mehr da, also gilt auch sein Barcode nicht weiter. */
    @Test
    fun mitDemLetztenWartendenFotoGehtDerBarcode() {
        starte()
        imUi { oeffne(hier) }
        zeige("Vorderseite aufnehmen")
        lies(BARCODE)
        val vorher = modell.ziel(hier)
        unlesbaresFotoVerwerfen()
        zeige("Vorderseite aufnehmen")
        warteBis { modell.ziel(hier).let { it != null && it != vorher } }
        regel.onNodeWithText("Barcode: ins Bild halten").assertExists()
    }

    /** G11: Hat das Buch noch ein Foto, bleiben Ziel und Barcode. */
    @Test
    fun solangeEinFotoBleibtBleibtDerBarcode() {
        var a = ""
        starte { a = buchMitVorderseite() }
        mitBarcodeBeiA { a }
        unlesbaresFotoVerwerfen()
        zeige("Barcode: $BARCODE")
        assertEquals(a, modell.ziel(hier))
    }

    /** G11: Wartet noch ein zweites Foto, bleiben mit dem Verwerfen des ersten Ziel und Barcode. */
    @Test
    fun solangeEinZweitesFotoWartetBleibtDerBarcode() {
        starte()
        imUi { oeffne(hier) }
        zeige("Vorderseite aufnehmen")
        lies(BARCODE)
        val vorher = modell.ziel(hier)
        for ((n, seite) in listOf("vorderseite", "rueckseite").withIndex()) {
            imUi { nimmAuf({ Kamerabild("kein Bild".toByteArray(), 0) }, "buch", seite) {} }
            warteBis { rohbilder().liste().size == n + 1 }
            warte()
        }
        val auftraege = rohbilder().offene()
        assertEquals(setOf(vorher), auftraege.map { it.aufnahme }.toSet())
        imUi { verwerfeRohbild(auftraege.first().bild) }
        warteBis { rohbilder().liste().size == 1 }
        warte()
        assertEquals(vorher, modell.ziel(hier))
        zeige("Barcode: $BARCODE")
    }

    /** D2 */
    @Test
    fun einCodeVorDerWahlGehoertKeinemBuch() {
        var a = ""
        sofort = BARCODE
        starte { a = buchMitVorderseite() }
        imUi { oeffne(hier) }
        zeige("Dieses Buch ist noch offen.")
        assertNull("der Code wurde nicht gelesen", sofort)
        tippe("Weiter mit diesem Buch")
        zeige("Buch fertig")
        warte()
        assertNull(bilder(a).single().barcode)
        regel.onNodeWithText("Barcode: ins Bild halten").assertExists()
    }

    /** D1: Nach dem Drehen gelten Barcode und Buchseite desselben Buchs weiter. */
    @Test
    fun barcodeUndSeiteUeberstehenDasDrehen() {
        modell = AppModell(app)
        val geraet = StateRestorationTester(regel)
        geraet.setContent { App() }
        imUi { oeffne(hier) }
        zeige("Vorderseite aufnehmen")
        lies(BARCODE)
        tippe("Rückseite")
        zeige("Rückseite aufnehmen")
        val ziel = modell.ziel(hier)
        geraet.emulateSavedInstanceStateRestore()
        zeige("Barcode: $BARCODE")
        zeige("Rückseite aufnehmen")
        assertEquals(ziel, modell.ziel(hier))
    }
}
