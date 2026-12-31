package io.github.tgd1975.kolophon.erfassung

import io.github.tgd1975.kolophon.erfassung.ui.Seite
import android.app.Application
import android.content.Context
import android.graphics.Bitmap
import android.os.Looper
import androidx.test.core.app.ApplicationProvider
import androidx.work.testing.TestListenableWorkerBuilder
import io.github.tgd1975.kolophon.api.Sammlung
import io.github.tgd1975.kolophon.api.Standort
import io.github.tgd1975.kolophon.api.VertragJson
import io.github.tgd1975.kolophon.erfassung.abgleich.AbgleichArbeit
import io.github.tgd1975.kolophon.erfassung.abgleich.Ablage
import io.github.tgd1975.kolophon.erfassung.daten.schreibeLang
import io.github.tgd1975.kolophon.erfassung.ui.AppModell
import io.github.tgd1975.kolophon.kamera.Kamerabild
import kotlinx.coroutines.runBlocking
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Before
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.RobolectricTestRunner
import org.robolectric.Shadows.shadowOf
import org.robolectric.annotation.GraphicsMode
import java.io.ByteArrayOutputStream

/** Dass das Eintragen der Fotos auch angestoßen wird: beim Auslösen, beim Start und im Hintergrund. */
@RunWith(RobolectricTestRunner::class)
@GraphicsMode(GraphicsMode.Mode.NATIVE)
class AnstossTest {
    private val app = ApplicationProvider.getApplicationContext<Application>() as KolophonApp
    private val sammlung = "probe-${System.nanoTime()}"
    private val db get() = app.behaelter.datenbank(sammlung)

    private fun echtesFoto() = ByteArrayOutputStream().also {
        Bitmap.createBitmap(64, 48, Bitmap.Config.ARGB_8888).compress(Bitmap.CompressFormat.JPEG, 90, it)
    }.toByteArray()

    @Before
    fun richteEin() {
        app.getSharedPreferences("einstellungen", Context.MODE_PRIVATE).edit()
            .putString("sammlung", VertragJson.encodeToString(Sammlung.serializer(), Sammlung(sammlung, "Probe", "aufloesen")))
            .putString("standort", VertragJson.encodeToString(Standort.serializer(), Standort("K03")))
            .commit()
        runBlocking {
            db.schreibeLang(
                Ablage.INFO,
                """{"backend":"lokal","version":"0.1.0","api":"v1","mindestversion_app":"0.1.0","faehigkeiten":[],
                "sammlung":{"kennung":"$sammlung","name":"Probe","zweck":"aufloesen"},"stand":null,
                "datenbestand":"00000000-0000-4000-8000-0000000000d1","letzte_aenderung":0,"letzte_rueckmeldung":0,
                "grenzen":{"bild_bytes":5000000,"bild_pixel":16000000,"bilder_je_aufnahme":200,"json_bytes":1000000}}""",
            )
        }
    }

    private fun warte(bis: () -> Boolean) {
        val ende = System.currentTimeMillis() + 10_000
        while (!bis() && System.currentTimeMillis() < ende) {
            shadowOf(Looper.getMainLooper()).idle()
            Thread.sleep(10)
        }
        assertTrue("nicht rechtzeitig", bis())
    }

    private fun bilder() = runBlocking { db.zugriff().alleBilder() }

    private fun rohbildLiegt() = runBlocking {
        app.behaelter.speicher(sammlung).merkeRohbild(
            app.behaelter.rohbilder(sammlung), echtesFoto(), 0, "regalfoto", Standort("K03", "B2"), null, null,
        )
    }

    /** TN1: Vom Knopf „Nächster Boden“ über das Auslösen bis zum Zeichen beim Bild. */
    @Test
    fun nachDemKnopfTraegtDasAusgeloesteFotoDasZeichen() {
        val speicher = app.behaelter.speicher(sammlung)
        val kasten = runBlocking {
            speicher.beginne("kasten", Standort("K03")).also { speicher.fuegeHinzu(it, Umgebung.bildOhneServer()) }
        }
        val modell = AppModell(app)
        // Wie auf der Seite: Der offene Kasten ist gewählt.
        modell.oeffne(Seite.Kasten)
        modell.waehle(Seite.Kasten, kasten)
        modell.naechsterBoden(kasten)
        modell.nimmAuf({ Kamerabild(echtesFoto(), 0) }, "kasten") {}
        warte { bilder().size == 2 }
        val neu = bilder().maxBy { it.stelle }.id
        assertEquals(kasten, runBlocking { db.zugriff().lies(Ablage.BODEN + neu) })
    }

    /** TN3 */
    @Test
    fun beimStartWirdNachgeholt() {
        rohbildLiegt()
        AppModell(app)
        warte { bilder().size == 1 }
    }

    /** TN3 */
    @Test
    fun derHintergrundlaufHoltNach() {
        rohbildLiegt()
        runBlocking { TestListenableWorkerBuilder<AbgleichArbeit.Arbeiter>(app).build().doWork() }
        assertEquals(1, bilder().size)
    }
}
