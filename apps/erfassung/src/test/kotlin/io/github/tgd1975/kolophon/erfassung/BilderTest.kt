package io.github.tgd1975.kolophon.erfassung

import android.graphics.Bitmap
import android.graphics.BitmapFactory
import androidx.compose.ui.test.junit4.createComposeRule
import androidx.compose.ui.test.onAllNodesWithContentDescription
import androidx.compose.ui.test.onNodeWithContentDescription
import io.github.tgd1975.kolophon.erfassung.ui.DateiBild
import io.github.tgd1975.kolophon.erfassung.ui.dekodiere
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Rule
import org.junit.Test
import org.junit.rules.TemporaryFolder
import org.junit.runner.RunWith
import org.robolectric.RobolectricTestRunner
import org.robolectric.annotation.Config
import org.robolectric.annotation.GraphicsMode

@RunWith(RobolectricTestRunner::class)
@GraphicsMode(GraphicsMode.Mode.NATIVE)
class BilderTest {
    @get:Rule val ordner = TemporaryFolder()

    @get:Rule val regel = createComposeRule()

    private fun png(breite: Int, hoehe: Int) = ordner.newFile("bild.png").also { datei ->
        val bild = Bitmap.createBitmap(breite, hoehe, Bitmap.Config.ARGB_8888)
        datei.outputStream().use { bild.compress(Bitmap.CompressFormat.PNG, 100, it) }
    }

    /** G8: Eine kleine Vorschau braucht nicht das große Bild im Speicher. */
    @Test
    @Config(qualifiers = "w411dp-h891dp-xhdpi")
    fun kleineVorschauenWerdenMitKleinerKanteGeladen() {
        val datei = png(2_000, 1_000)
        regel.setContent { DateiBild(datei.path, "Vorschau") }
        regel.waitUntil(5_000) {
            regel.onAllNodesWithContentDescription("Vorschau").fetchSemanticsNodes().isNotEmpty()
        }
        val breite = regel.onNodeWithContentDescription("Vorschau").fetchSemanticsNode().size.width
        assertTrue("$breite", breite in 256..512)
    }

    /** G8: Reicht der Speicher nicht, fehlt das Bild; die App läuft weiter. */
    @Test
    fun zuWenigSpeicherIstWieKeinBild() {
        val datei = png(100, 100)
        assertNull(
            dekodiere(datei) { pfad, optionen ->
                if (!optionen.inJustDecodeBounds) throw OutOfMemoryError()
                BitmapFactory.decodeFile(pfad, optionen)
            },
        )
    }

    /** Ein Bild mit riesigen Maßen kann in wenigen Bytes stecken. */
    @Test
    fun grosseBilderWerdenVerkleinertGeladen() {
        val datei = ordner.newFile("gross.png")
        val bild = Bitmap.createBitmap(6_000, 1_500, Bitmap.Config.ARGB_8888)
        datei.outputStream().use { bild.compress(Bitmap.CompressFormat.PNG, 100, it) }
        val geladen = dekodiere(datei)!!
        assertTrue("${geladen.width}", geladen.width in 750..2_048)
        assertEquals(geladen.width / 4, geladen.height)
    }

    @Test
    fun keinBildBleibtLeer() {
        assertNull(dekodiere(ordner.newFile("kein-bild").apply { writeText("x") }))
        assertNull(dekodiere(ordner.root.resolve("fehlt")))
    }
}
