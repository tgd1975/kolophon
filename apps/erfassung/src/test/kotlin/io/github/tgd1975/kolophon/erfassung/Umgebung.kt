package io.github.tgd1975.kolophon.erfassung

import android.content.Context
import androidx.test.core.app.ApplicationProvider
import io.github.tgd1975.kolophon.api.ApiKlient
import io.github.tgd1975.kolophon.api.Serveradresse
import io.github.tgd1975.kolophon.api.Standort
import io.github.tgd1975.kolophon.erfassung.abgleich.Abgleich
import io.github.tgd1975.kolophon.erfassung.abgleich.Uhr
import io.github.tgd1975.kolophon.erfassung.daten.Dateien
import io.github.tgd1975.kolophon.erfassung.daten.Datenbank
import io.github.tgd1975.kolophon.erfassung.daten.Zeitstempel
import io.github.tgd1975.kolophon.erfassung.fach.Speicher
import io.github.tgd1975.kolophon.kamera.Bildguete
import io.github.tgd1975.kolophon.kamera.FertigesBild
import kotlinx.coroutines.runBlocking
import java.io.File

/** Uhr zum Stellen: verstellen ändert die Wanduhr, neustart zählt den Start weiter. */
class TestUhr(var wahr: Long) : Uhr {
    var vorlauf = 0L
    private var laufzeit = 100_000L
    private var start = 1

    fun vergehe(ms: Long) {
        wahr += ms
        laufzeit += ms
    }

    fun neustart() {
        start++
        laufzeit = 30_000
    }

    override fun jetzt() = Zeitstempel(wahr + vorlauf, wahr + vorlauf - laufzeit, start)
}

/** App ohne Gerät: echte Datenbank und Dateien, nachgestellter Server, Uhr zum Stellen. */
class Umgebung(private val name: String = "test-${System.nanoTime()}") {
    companion object {
        fun bildOhneServer(inhalt: String = "bild-${System.nanoTime()}") = FertigesBild(
            byteArrayOf(-1, -40) + inhalt.toByteArray() + byteArrayOf(-1, -39),
            "vorschau".toByteArray(),
            Bildguete(100.0, 100.0),
        )
    }

    val context: Context = ApplicationProvider.getApplicationContext()
    val server = NachgestellterServer().apply { starte() }
    val uhr = TestUhr(server.jetzt - 1_000)
    val dateien = Dateien(File(context.filesDir, name))
    val geraet = "00000000-0000-4000-8000-0000000000e1"
    var db = Datenbank.oeffne(context, name)
    val zugriff get() = db.zugriff()
    val speicher get() = Speicher(db, dateien, uhr, "probe-a", geraet)

    fun klient(schluessel: String = server.schluessel) =
        // Reichlich: Unter Last braucht die erste Anfrage samt Schemaprüfung länger als eine Sekunde.
        // Abbrüche stellt der Server nach, kein Test wartet auf das Zeitlimit.
        ApiKlient(Serveradresse.lese(server.adresse)!!, schluessel, zeitlimitMs = 20_000)

    fun abgleich(schluessel: String = server.schluessel) = Abgleich(db, dateien, klient(schluessel), uhr, "probe-a")

    fun laufe() = runBlocking { abgleich().laufe() }

    /** Wie nach dem Tod des Prozesses: Datenbank zu und von der Platte neu geöffnet. */
    fun neustartDerApp() {
        db.close()
        db = Datenbank.oeffne(context, name)
    }

    fun bild(inhalt: String = "bild-${System.nanoTime()}") = bildOhneServer(inhalt)

    /** Eine abgeschlossene Aufnahme mit so vielen Bildern. */
    fun aufnahme(bilder: Int = 1, art: String = "regalfoto", standort: Standort = Standort("K03", "B2")): String =
        runBlocking {
            val id = speicher.beginne(art, standort)
            repeat(bilder) { speicher.fuegeHinzu(id, bild()) }
            speicher.schliesse(id)
            id
        }

    fun ende() {
        db.close()
        server.stoppe()
        check(server.verstoesse.isEmpty()) { "Verstöße gegen den Vertrag: ${server.verstoesse}" }
    }
}
