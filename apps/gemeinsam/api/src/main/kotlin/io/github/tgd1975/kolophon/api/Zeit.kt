package io.github.tgd1975.kolophon.api

import java.time.Instant
import java.time.temporal.ChronoUnit

/** Zeiten im Vertrag: ISO 8601 in UTC mit Z, höchstens auf Millisekunden. */
object Zeit {
    fun text(millis: Long): String = Instant.ofEpochMilli(millis).truncatedTo(ChronoUnit.MILLIS).toString()

    fun millis(text: String): Long = Instant.parse(text).toEpochMilli()
}
