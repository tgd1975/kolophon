package io.github.tgd1975.kolophon.erfassung.daten

import java.io.File
import java.io.FileOutputStream
import java.security.MessageDigest

/** Bilder im privaten Speicher der App. Jede Datei entsteht vollständig oder gar nicht. */
class Dateien(private val wurzel: File) {
    fun original(bild: String) = File(wurzel, "aufnahmen/$bild.jpg")

    fun vorschau(bild: String) = File(wurzel, "vorschau/$bild.jpg")

    /** Vom Server geholte Bilder, benannt nach Prüfsumme und Größe. */
    fun vomServer(sha256: String, groesse: String) = File(wurzel, "server/$sha256-$groesse")

    fun schreibe(ziel: File, inhalt: ByteArray) {
        ziel.parentFile!!.mkdirs()
        // Ein eigener Name je Aufruf: Zwei dürfen dieselbe Datei gleichzeitig holen.
        val halb = File.createTempFile("halb", ".tmp", ziel.parentFile)
        FileOutputStream(halb).use {
            it.write(inhalt)
            it.fd.sync()
        }
        check(halb.renameTo(ziel)) { "Datei lässt sich nicht speichern" }
    }

    companion object {
        fun sha256(inhalt: ByteArray): String =
            MessageDigest.getInstance("SHA-256").digest(inhalt).joinToString("") { "%02x".format(it) }
    }
}
