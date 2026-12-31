package io.github.tgd1975.kolophon.erfassung

import android.content.Context
import androidx.test.core.app.ApplicationProvider
import androidx.work.ListenableWorker
import androidx.work.NetworkType
import io.github.tgd1975.kolophon.api.Serveradresse
import io.github.tgd1975.kolophon.erfassung.abgleich.AbgleichArbeit
import io.github.tgd1975.kolophon.erfassung.abgleich.Ergebnis
import org.junit.Assert.assertEquals
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.RobolectricTestRunner
import org.w3c.dom.Element
import java.io.File
import javax.xml.parsers.DocumentBuilderFactory

@RunWith(RobolectricTestRunner::class)
class PlattformTest {
    private fun xml(pfad: String) =
        DocumentBuilderFactory.newInstance().newDocumentBuilder().parse(File(pfad)).documentElement

    private fun Element.alle(name: String) =
        getElementsByTagName(name).let { liste -> (0 until liste.length).map { liste.item(it) as Element } }

    @Test
    fun androidLaesstUnverschluesseltNurZum127001Zu() {
        val regeln = xml("src/main/res/xml/netzregeln.xml")
        assertEquals("false", regeln.alle("base-config").single().getAttribute("cleartextTrafficPermitted"))
        val ausnahme = regeln.alle("domain-config").single()
        assertEquals("true", ausnahme.getAttribute("cleartextTrafficPermitted"))
        assertEquals(listOf("127.0.0.1"), ausnahme.alle("domain").map { it.textContent.trim() })
        assertEquals("false", ausnahme.alle("domain").single().getAttribute("includeSubdomains"))
    }

    @Test
    fun manifestNutztDieRegelnUndSichertNichtsInDieCloud() {
        val app = xml("src/main/AndroidManifest.xml").alle("application").single()
        assertEquals("@xml/netzregeln", app.getAttribute("android:networkSecurityConfig"))
        assertEquals("false", app.getAttribute("android:allowBackup"))
        assertEquals("@xml/nichts_sichern", app.getAttribute("android:dataExtractionRules"))
    }

    @Test
    fun hintergrundArbeitWartetAufsNetzAusserUeberUsb() {
        val context: Context = ApplicationProvider.getApplicationContext()
        val usb = Serveradresse.lese("http://127.0.0.1:8000")!!
        val wlan = Serveradresse.lese("https://rechner.example")!!
        assertEquals(NetworkType.NOT_REQUIRED, AbgleichArbeit.bedingungen(usb).requiredNetworkType)
        assertEquals(NetworkType.CONNECTED, AbgleichArbeit.bedingungen(wlan).requiredNetworkType)
        assertEquals(ListenableWorker.Result.retry(), AbgleichArbeit.ergebnis(Ergebnis.SPAETER))
        assertEquals(ListenableWorker.Result.success(), AbgleichArbeit.ergebnis(Ergebnis.FERTIG))
        assertEquals(ListenableWorker.Result.success(), AbgleichArbeit.ergebnis(Ergebnis.ANGEHALTEN))
        context.packageName
    }
}
