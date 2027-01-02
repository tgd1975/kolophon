package io.github.tgd1975.kolophon.api

/** Feste Werte aus gemeinsam.schema.json, in der Reihenfolge des Vertrags. */
object Werte {
    val SEITEN = listOf("vorderseite", "ruecken", "rueckseite", "impressum")
    val STATUS = listOf(
        "offen", "zurueckgehalten", "verkaufen", "antiquariat", "spenden", "entnommen", "abgegeben", "vorhanden",
    )
    val WERTARTEN = listOf(
        "persoenlich", "bibliophil", "historisch", "regional_thematisch", "selten", "zusammenhang", "geld",
        "unbestimmt",
    )
    val ENTSCHEIDUNGEN = listOf("behalten", "familie", "antiquariat", "archiv_bibliothek", "doch_verkaufen")
    /** Die Hindernisse in `hinweis` der Verkaufsvorschläge, im Vertrag `$defs/Hindernis`. */
    const val TITEL_EINTRAGEN = "Titel eintragen"
    const val VON_HAND_PRUEFEN = "Von Hand prüfen"
    val HINDERNISSE = listOf(TITEL_EINTRAGEN, VON_HAND_PRUEFEN)
    val FELDER = listOf(
        "titel", "autoren", "uebersetzer", "illustratoren", "originaltitel", "originalsprache", "reihe", "band",
        "verlag", "auflage", "erscheinungsjahr", "druckjahr", "isbn", "sprache", "zustand", "signiert", "widmung",
    )
    val GRUENDE_ENDGUELTIG = setOf(
        "schema", "inhalt_abweichend", "zweck_falsch", "vorgemerkt", "isbn_ungueltig",
        "plan_widerspruechlich", "kasten_vergeben",
    )
    const val TEXT_MAX = 500
    const val LANGTEXT_MAX = 2000
    val CODE = Regex("[A-Za-z0-9_-]{1,32}")
    val SAMMLUNG = Regex("[a-z][a-z0-9-]{0,39}")
    val SPRACHE = Regex("[a-z]{2,3}")
    val BARCODE = Regex("[0-9]{8,14}")
}
