package io.github.tgd1975.kolophon.erfassung.daten

import androidx.room.withTransaction

/*
 * Android liest aus SQLite nur Zeilen bis etwa 2 MB. Große Antworten liegen deshalb in Teilen:
 * "name", "name#1", "name#2" und so weiter.
 */

private const val TEIL = 250_000

private fun teile(inhalt: String): List<String> {
    val teile = mutableListOf<String>()
    var ab = 0
    while (ab < inhalt.length) {
        var bis = minOf(ab + TEIL, inhalt.length)
        // Kein Ersatzzeichenpaar durchschneiden.
        if (bis < inhalt.length && inhalt[bis - 1].isHighSurrogate()) bis--
        teile += inhalt.substring(ab, bis)
        ab = bis
    }
    return teile.ifEmpty { listOf("") }
}

/** Setzt die Teile aus allen gelesenen Zeilen wieder zusammen. */
fun zusammengesetzt(werte: Map<String, String>, name: String): String? {
    val erster = werte[name] ?: return null
    val rest = generateSequence(1) { it + 1 }.map { werte["$name#$it"] }.takeWhile { it != null }
    return erster + rest.joinToString("")
}

suspend fun Datenbank.schreibeLang(name: String, inhalt: String) = withTransaction {
    val z = zugriff()
    z.entferneMitTeilen(name)
    teile(inhalt).forEachIndexed { i, teil -> z.schreibe(AblageZeile(if (i == 0) name else "$name#$i", teil)) }
}

suspend fun Datenbank.liesLang(name: String): String? = withTransaction {
    val z = zugriff()
    val werte = HashMap<String, String>()
    z.lies(name)?.let { werte[name] = it } ?: return@withTransaction null
    var i = 1
    while (true) {
        werte["$name#$i"] = z.lies("$name#$i") ?: break
        i++
    }
    zusammengesetzt(werte, name)
}
