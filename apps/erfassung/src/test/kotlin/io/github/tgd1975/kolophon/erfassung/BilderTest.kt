package io.github.tgd1975.kolophon.erfassung

import android.graphics.Bitmap
import io.github.tgd1975.kolophon.erfassung.ui.dekodiere
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Rule
import org.junit.Test
import org.junit.rules.TemporaryFolder
import org.junit.runner.RunWith
import org.robolectric.RobolectricTestRunner
import org.robolectric.annotation.GraphicsMode

@RunWith(RobolectricTestRunner::class)
@GraphicsMode(GraphicsMode.Mode.NATIVE)
class BilderTest {
    @get:Rule val ordner = TemporaryFolder()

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
