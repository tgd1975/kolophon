package io.github.tgd1975.kolophon.erfassung.daten

import java.io.File
import java.io.FileOutputStream
import java.security.MessageDigest

/** Bilder im privaten Speicher der App. Jede Datei entsteht vollständig oder gar nicht. */
class Dateien(private val wurzel: File) {
    fun original(bild: String) = File(wurzel, "aufnahmen/$bild.jpg")

    fun vorschau(bild: String) = File(wurzel, "vorschau/$bild.jpg")

    /** Das Bild, wie es die Kamera geliefert hat, bis es eingetragen ist. */
    fun rohbild(bild: String) = File(wurzel, "roh/$bild.jpg")

    fun auftrag(bild: String) = File(wurzel, "roh/$bild.json")

    fun auftraege(): List<File> = File(wurzel, "roh").listFiles { f -> f.name.endsWith(".json") }?.toList().orEmpty()

    /** Vom Server geholte Bilder, benannt nach Prüfsumme und Größe. */
    fun vomServer(sha256: String, groesse: String) = File(wurzel, "server/$sha256-$groesse")

    /**
     * Räumt weg, was ein Abbruch liegen ließ: Bilder ohne Zeile in der Datenbank und halbe Dateien.
     * Nur was vor [vor] entstanden ist, damit kein laufender Vorgang etwas verliert. Vom Server
     * Geholtes und Rohbilder mit Auftrag bleiben.
     */
    fun raeume(bekannt: Set<String>, vor: Long) {
        // Nach Ordner und Dateiname: Derselbe Ort kann unter verschiedenen Pfaden erreichbar sein.
        fun name(datei: File) = "${datei.parentFile?.name}/${datei.name}"
        val namen = bekannt.map { name(File(it)) }.toSet()
        for (datei in wurzel.walkBottomUp().filter { it.isFile && it.lastModified() < vor }) {
            val weg = when {
                datei.name.startsWith("halb") && datei.name.endsWith(".tmp") -> true
                datei.parentFile?.name in setOf("aufnahmen", "vorschau") -> name(datei) !in namen
                datei.parentFile?.name == "roh" && datei.extension == "jpg" -> !auftrag(datei.nameWithoutExtension).exists()
                else -> false
            }
            if (weg) datei.delete()
        }
    }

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
