package io.github.tgd1975.kolophon.erfassung

import android.content.Context
import androidx.test.core.app.ApplicationProvider
import androidx.work.ListenableWorker
import androidx.work.NetworkType
import androidx.work.WorkInfo
import androidx.work.WorkManager
import androidx.work.testing.WorkManagerTestInitHelper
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
        val usb = Serveradresse.lese("http://127.0.0.1:8000")!!
        val wlan = Serveradresse.lese("https://rechner.example")!!
        assertEquals(NetworkType.NOT_REQUIRED, AbgleichArbeit.bedingungen(usb).requiredNetworkType)
        assertEquals(NetworkType.CONNECTED, AbgleichArbeit.bedingungen(wlan).requiredNetworkType)
        assertEquals(ListenableWorker.Result.retry(), AbgleichArbeit.ergebnis(Ergebnis.SPAETER))
        assertEquals(ListenableWorker.Result.success(), AbgleichArbeit.ergebnis(Ergebnis.FERTIG))
        assertEquals(ListenableWorker.Result.success(), AbgleichArbeit.ergebnis(Ergebnis.ANGEHALTEN))
    }

    /** T15: Geplant werden ein Lauf sofort und einer alle Viertelstunde, beide mit der Netzbedingung. */
    @Test
    fun abgleichWirdEinmalUndRegelmaessigGeplant() {
        val context: Context = ApplicationProvider.getApplicationContext()
        WorkManagerTestInitHelper.initializeTestWorkManager(context)
        val arbeit = WorkManager.getInstance(context)
        fun geplant(name: String) = arbeit.getWorkInfosForUniqueWork(name).get().single()

        AbgleichArbeit.plane(context, Serveradresse.lese("https://rechner.example")!!)

        assertEquals(NetworkType.CONNECTED, geplant("abgleich").constraints.requiredNetworkType)
        assertEquals(WorkInfo.State.ENQUEUED, geplant("abgleich").state)
        assertEquals(NetworkType.CONNECTED, geplant("abgleich-regelmaessig").constraints.requiredNetworkType)
        assertEquals(15 * 60_000L, geplant("abgleich-regelmaessig").periodicityInfo!!.repeatIntervalMillis)
    }
}
