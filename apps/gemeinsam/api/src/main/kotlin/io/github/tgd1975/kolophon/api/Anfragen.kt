package io.github.tgd1975.kolophon.api

import kotlinx.serialization.Serializable

/* Anfragen sind geschlossen: Nur Felder des Vertrags, leere Angaben werden weggelassen. */

@Serializable
data class Standort(
    val kasten: String,
    val boden: String? = null,
    val raum: String? = null,
    val reihe: Int? = null,
    val position: Int? = null,
)

@Serializable
data class Punkt(val x: Double, val y: Double)

@Serializable
data class AufnahmeAnlegen(
    val aufnahme: String,
    val sammlung: String,
    val geraet: String,
    val art: String,
    val standort: Standort,
    val begonnen: String,
    val exemplar: String? = null,
)

@Serializable
data class BildAngabe(
    val bild: String,
    val sha256: String,
    val aufgenommen: String,
    val seite: String? = null,
    val barcode: String? = null,
    /** Der Mensch hat vor diesem Bild den nächsten Boden darunter begonnen; false bleibt ungesendet. */
    val naechster_boden: Boolean = false,
)

@Serializable
data class AufnahmeAbschluss(val anzahl: Int, val bilder: List<BildAngabe>, val abgeschlossen: String)
