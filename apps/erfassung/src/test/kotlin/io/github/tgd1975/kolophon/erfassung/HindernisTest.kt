package io.github.tgd1975.kolophon.erfassung

import android.app.Application
import android.content.Context
import android.os.Looper
import androidx.compose.ui.semantics.SemanticsProperties
import androidx.compose.ui.semantics.getOrNull
import androidx.compose.ui.test.assertIsEnabled
import androidx.compose.ui.test.assertIsNotEnabled
import androidx.compose.ui.test.SemanticsMatcher
import androidx.compose.ui.test.hasClickAction
import androidx.compose.ui.test.hasSetTextAction
import androidx.compose.ui.test.hasText
import androidx.compose.ui.test.junit4.createComposeRule
import androidx.compose.ui.test.onNodeWithText
import androidx.compose.ui.test.performClick
import androidx.compose.ui.test.performScrollTo
import androidx.compose.ui.test.performTextInput
import androidx.test.core.app.ApplicationProvider
import io.github.tgd1975.kolophon.api.Eingabe
import io.github.tgd1975.kolophon.api.Sammlung
import io.github.tgd1975.kolophon.api.Standort
import io.github.tgd1975.kolophon.api.VertragJson
import io.github.tgd1975.kolophon.api.Zeit
import io.github.tgd1975.kolophon.erfassung.abgleich.Ablage
import io.github.tgd1975.kolophon.erfassung.daten.EintragZeile
import io.github.tgd1975.kolophon.erfassung.daten.EreignisZeile
import io.github.tgd1975.kolophon.erfassung.daten.Quelle
import io.github.tgd1975.kolophon.erfassung.daten.Zustand
import io.github.tgd1975.kolophon.erfassung.daten.schreibeLang
import io.github.tgd1975.kolophon.erfassung.ui.AppModell
import io.github.tgd1975.kolophon.erfassung.ui.Rahmen
import io.github.tgd1975.kolophon.erfassung.ui.Seite
import kotlinx.coroutines.runBlocking
import kotlinx.serialization.json.JsonPrimitive
import org.junit.Assert.assertEquals
import org.junit.Before
import org.junit.Rule
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.RobolectricTestRunner
import org.robolectric.Shadows.shadowOf
import org.robolectric.annotation.Config
import org.robolectric.annotation.GraphicsMode

private const val TITEL_FEHLT = "Titel eintragen"
private const val VON_HAND = "Von Hand prüfen"
private const val GILT = "„Doch verkaufen“ gilt, bis sich am Buch etwas ändert, etwa durch ein neues Foto."
private const val GESENDET = "Freigabe gesendet. Die Liste zeigt sie, sobald sie verarbeitet ist."

private fun id(n: Int) = "00000000-0000-4000-8000-%012d".format(n)

/** Ein Hindernis im `hinweis`: Die App bietet an, was nur ein Mensch lösen kann. */
@RunWith(RobolectricTestRunner::class)
@GraphicsMode(GraphicsMode.Mode.NATIVE)
@Config(qualifiers = "w411dp-h891dp-xhdpi")
class HindernisTest {
    @get:Rule val regel = createComposeRule()

    private val app: KolophonApp = ApplicationProvider.getApplicationContext<Application>() as KolophonApp

    @Before
    fun richteEin() {
        val sammlung = Sammlung("probe-${System.nanoTime()}", "Probesammlung", "aufloesen")
        app.getSharedPreferences("einstellungen", Context.MODE_PRIVATE).edit()
            .putString("sammlung", VertragJson.encodeToString(Sammlung.serializer(), sammlung))
            .putString("standort", VertragJson.encodeToString(Standort.serializer(), Standort("K03", "B2")))
            .commit()
    }

    private val db get() = app.behaelter.datenbank(app.behaelter.einstellungen.sammlung!!.kennung)

    private fun modell(seite: Seite = Seite.Posteingang, vorher: suspend () -> Unit): AppModell {
        runBlocking { vorher() }
        val modell = AppModell(app)
        regel.setContent { Rahmen(modell) }
        regel.runOnUiThread { modell.oeffne(seite) }
        return modell
    }

    private fun vorschlag(
        n: Int, hinweis: String?, titel: String? = "Erfundenes Buch $n",
        status: String = "offen", gesperrt: Boolean = false, isbn: String? = null, ausScan: Boolean = false,
    ) =
        """{"exemplar":"${id(n)}","standort":{"kasten":"K0$n"},"titel":${titel?.let { "\"$it\"" }},"autoren":[],
        "ruecken_bild":null,"weg":null,"hinweis":${hinweis?.let { "\"$it\"" }},"begruendung":null,
        "zurueckgehalten":$gesperrt,"isbn":${isbn?.let { "\"$it\"" }},"isbn_aus_scan":$ausScan,"status":"$status"}"""

    /** Wie beim Abgleich kommen die Vorschläge mit den besonderen Büchern, hier zunächst keinen. */
    private suspend fun vorschlaege(vararg eintraege: String, weiter: String? = null, besondere: Boolean = true) {
        if (besondere) besondere()
        db.schreibeLang(
            Ablage.VORSCHLAEGE,
            """{"stand":null,"eintraege":[${eintraege.joinToString(",")}],"weiter":${weiter?.let { "\"$it\"" }}}""",
        )
    }

    private suspend fun besondere(vararg eintraege: String) = db.schreibeLang(
        Ablage.BESONDERE, """{"stand":null,"buecher":[${eintraege.joinToString(",")}]}""",
    )

    private fun besonderes(n: Int, entscheidung: String? = null) =
        """{"exemplar":"${id(n)}","standort":{"kasten":"K0$n"},"autoren":[],"titel":"Erfundenes Buch $n",
        "ruecken_bild":null,"gruende":[{"art_des_werts":"historisch","grund":"Erfundener Grund",
        "beleg":"Erfunden","quelle":"regel","sicherheit":null}],"entscheidung":${entscheidung?.let { "\"$it\"" }},
        "entschieden":null,"notiz":null}"""

    private suspend fun buch(n: Int, vorgemerkt: Boolean) = db.zugriff().setze(
        EintragZeile(
            Quelle.RUECKMELDUNG, "buch", id(n), n.toLong(), Zeit.text(1_000),
            """{"exemplar":"${id(n)}","aufnahme":null,"standort":{"kasten":"K0$n"},"erkennung":"sicher",
            "bestaetigt":false,"autor":null,"titel":"Erfundenes Buch $n","verlag":null,"sprache":null,"schrift":null,
            "ausgabe":null,"vorschlaege":[],"vorgemerkt":$vorgemerkt,"ruecken_bild":null}""",
            false,
        ),
    )

    private fun ereignisse(): List<EreignisZeile> = runBlocking { db.zugriff().ereignisse() }

    private fun zeige(text: String) = regel.waitUntil(5_000) {
        regel.onAllNodes(hasText(text, substring = true)).fetchSemanticsNodes().isNotEmpty()
    }

    private fun fehlt(text: String) = regel.onNode(hasText(text, substring = true)).assertDoesNotExist()

    /** Ein Dialog mit Textfeld wird unter Robolectric nie ruhig: die Testuhr von Hand weiterstellen. */
    private fun vonHand(tun: () -> Unit) {
        regel.mainClock.autoAdvance = false
        tun()
        repeat(20) {
            regel.mainClock.advanceTimeByFrame()
            shadowOf(Looper.getMainLooper()).idle()
        }
    }

    /** Der Knopf heißt wie der Hinweis darüber. */
    private val titelKnopf = SemanticsMatcher("nur „$TITEL_FEHLT“") { knoten ->
        knoten.config.getOrNull(SemanticsProperties.Text)?.map { it.text } == listOf(TITEL_FEHLT)
    } and hasClickAction()

    private fun tippe(text: String) = vonHand { regel.onNodeWithText(text).performScrollTo().performClick() }

    private fun warteAufEreignis(art: String): EreignisZeile {
        regel.mainClock.autoAdvance = true
        regel.waitUntil(5_000) { ereignisse().any { it.art == art } }
        return ereignisse().single { it.art == art }
    }

    private fun entscheideDochVerkaufen() {
        tippe("Entscheiden")
        regel.onNodeWithText(GILT).assertExists()
        regel.onNodeWithText("Doch verkaufen").assertIsEnabled()
        vonHand { regel.onNodeWithText("Doch verkaufen").performClick() }
        vonHand { regel.onNodeWithText("Speichern").performClick() }
    }

    private fun freigabeOhneArten() {
        val daten = warteAufEreignis("entscheidung_besonders").daten
        assertEquals(true, """"entscheidung":"doch_verkaufen"""" in daten)
        assertEquals(true, """"arten":[]""" in daten)
    }

    @Test
    fun vonHandPruefenZeigtWorumEsGehtUndErlaubtDieFreigabe() {
        modell { vorschlaege(vorschlag(1, VON_HAND)) }
        zeige(VON_HAND)
        regel.onNodeWithText("Erfundenes Buch 1").assertExists()
        regel.onNodeWithText("Das Einordnen ist hier nicht gelungen.").assertExists()
        regel.onNode(titelKnopf).assertDoesNotExist()
        fehlt("Noch keine Rückmeldungen.")
        entscheideDochVerkaufen()
        freigabeOhneArten()
    }

    @Test
    fun titelEintragenFuehrtZurKorrekturUndDieFreigabeStehtDaneben() {
        modell { vorschlaege(vorschlag(1, TITEL_FEHLT, titel = null)) }
        zeige(TITEL_FEHLT)
        regel.onNodeWithText("Ohne Titel lässt sich das Buch nicht einordnen.").assertExists()
        regel.onNodeWithText("Entscheiden").assertExists()
        vonHand { regel.onNode(titelKnopf).performScrollTo().performClick() }
        vonHand { regel.onNode(hasSetTextAction()).performTextInput("Neuer erfundener Titel") }
        vonHand { regel.onNodeWithText("Speichern").performClick() }
        val daten = warteAufEreignis("angabe_korrigiert").daten
        assertEquals(true, """"feld":"titel"""" in daten)
        assertEquals(true, "Neuer erfundener Titel" in daten)
        zeige("Titel „Neuer erfundener Titel“ ist noch nicht verarbeitet.")
        entscheideDochVerkaufen()
        freigabeOhneArten()
    }

    /** Ein Grund, der bei offenem Dialog dazukommt, will gesehen sein: neu wählen. */
    @Test
    fun einNeuerGrundBeiOffenemDialogVerlangtEineNeueWahl() {
        modell { vorschlaege(vorschlag(1, VON_HAND)) }
        zeige(VON_HAND)
        tippe("Entscheiden")
        vonHand { regel.onNodeWithText("Doch verkaufen").performClick() }
        regel.onNodeWithText("Speichern").assertIsEnabled()
        runBlocking { besondere(besonderes(1)) }
        // Die Datenbank meldet sich von einem anderen Thread: erst ihr Zeit lassen, dann nachsehen.
        repeat(100) {
            Thread.sleep(10)
            regel.mainClock.advanceTimeByFrame()
            shadowOf(Looper.getMainLooper()).idle()
        }
        regel.onNodeWithText("Erfundener Grund", substring = true).assertExists()
        regel.onNodeWithText("Speichern").assertIsNotEnabled()
        assertEquals(emptyList<EreignisZeile>(), ereignisse())
    }

    /** Erkannt werden genau die zwei Texte des Vertrags. */
    @Test
    fun andereTexteWerdenNurAngezeigt() {
        val texte = listOf("Einordnung steht aus", "scannen", "von hand prüfen")
        val modell = modell {
            vorschlaege(*texte.mapIndexed { i, text -> vorschlag(i + 1, text) }.toTypedArray())
        }
        zeige("Noch keine Rückmeldungen.")
        fehlt("Erfundenes Buch")
        regel.onNodeWithText("Entscheiden").assertDoesNotExist()
        regel.runOnUiThread { modell.oeffne(Seite.Buch(id(1))) }
        zeige("liegt am Handy noch nichts vor")
        regel.onNodeWithText("Entscheiden").assertDoesNotExist()
        regel.runOnUiThread { modell.oeffne(Seite.Verkauf) }
        zeige("Vorschläge")
        regel.onNodeWithText("Vorschläge").performClick()
        texte.forEach { zeige(it) }
    }

    /** Ein gesperrtes Buch, dessen Gründe fehlen, lässt sich auch mit Hindernis nicht freigeben. */
    @Test
    fun beiEinemGesperrtenBuchBleibtDieSperreBisDieGruendeDaSind() {
        modell {
            buch(1, vorgemerkt = true)
            vorschlaege(vorschlag(1, VON_HAND))
        }
        zeige(VON_HAND)
        tippe("Entscheiden")
        regel.onNodeWithText("Doch verkaufen").assertIsNotEnabled()
    }

    private suspend fun entschiedenesBuch() {
        buch(1, vorgemerkt = true)
        val speicher = app.behaelter.speicher(app.behaelter.einstellungen.sammlung!!.kennung)
        speicher.gib(Eingabe.EntscheidungBesonders(id(1), "behalten", emptyList(), null))
    }

    /** Entschieden und ohne Gründe, etwa nach einem alten Grund der KI: Neu entscheiden geht ganz. */
    @Test
    fun einEntschiedenesBuchOhneGruendeLaesstSichDochVerkaufen() {
        val modell = modell {
            entschiedenesBuch()
            besondere()
        }
        regel.runOnUiThread { modell.oeffne(Seite.Buch(id(1))) }
        zeige("Neu entscheiden")
        tippe("Neu entscheiden")
        regel.onNodeWithText("Doch verkaufen").assertIsEnabled()
        vonHand { regel.onNodeWithText("Doch verkaufen").performClick() }
        vonHand { regel.onNodeWithText("Speichern").performClick() }
        regel.mainClock.autoAdvance = true
        regel.waitUntil(5_000) { ereignisse().size == 2 }
        val daten = ereignisse().single { "doch_verkaufen" in it.daten }.daten
        assertEquals(true, """"arten":[]""" in daten)
        // Schon vor dem Abgleich ist das Buch frei.
        regel.waitUntil(5_000) {
            regel.onAllNodes(hasText("Vorgemerkt und gesperrt", substring = true)).fetchSemanticsNodes().isEmpty()
        }
        fehlt("Neu entscheiden")
    }

    /** Ohne die Liste der besonderen Bücher ist unbekannt, ob außer der Entscheidung noch Gründe halten. */
    @Test
    fun einEntschiedenesBuchWartetAufDieListeDerBesonderen() {
        val modell = modell { entschiedenesBuch() }
        regel.runOnUiThread { modell.oeffne(Seite.Buch(id(1))) }
        zeige("Neu entscheiden")
        tippe("Neu entscheiden")
        regel.onNodeWithText("Die Gründe sind noch nicht geladen", substring = true).assertExists()
        regel.onNodeWithText("Doch verkaufen").assertIsNotEnabled()
    }

    /** `arten` nennt die Gründe des Buchs, und der Mensch sieht sie, bevor er freigibt. */
    @Test
    fun mitGruendenStehenSieImDialogUndGehenMit() {
        modell {
            vorschlaege(vorschlag(1, VON_HAND), besondere = false)
            besondere(besonderes(1, "doch_verkaufen"))
        }
        zeige(VON_HAND)
        tippe("Entscheiden")
        regel.onNodeWithText("Historisch: Erfundener Grund").assertExists()
        vonHand { regel.onNodeWithText("Doch verkaufen").performClick() }
        vonHand { regel.onNodeWithText("Speichern").performClick() }
        val daten = warteAufEreignis("entscheidung_besonders").daten
        assertEquals(true, """"arten":["historisch"]""" in daten)
    }

    /** Zurückgehaltene Bücher laufen über ihre Gründe, nicht über das Hindernis. */
    @Test
    fun zurueckgehalteneBuecherLaufenUeberDieBesonderen() {
        val modell = modell {
            vorschlaege(vorschlag(1, VON_HAND, status = "zurueckgehalten", gesperrt = true), besondere = false)
            besondere(besonderes(1))
        }
        zeige("Noch keine Rückmeldungen.")
        fehlt("Erfundenes Buch")
        regel.runOnUiThread { modell.oeffne(Seite.Buch(id(1))) }
        zeige("Erfundenes Buch 1")
        fehlt(VON_HAND)
        tippe("Entscheiden")
        regel.onNodeWithText("Historisch: Erfundener Grund").assertExists()
        regel.onNodeWithText("Doch verkaufen").assertIsEnabled()
    }

    /** Ohne die Liste der besonderen Bücher ist unbekannt, ob es Gründe gibt. */
    @Test
    fun ohneGeladeneGruendeBleibtDieSperre() {
        modell { vorschlaege(vorschlag(1, VON_HAND), besondere = false) }
        zeige(VON_HAND)
        tippe("Entscheiden")
        regel.onNodeWithText("Doch verkaufen").assertIsNotEnabled()
    }

    /** Wurde schon anders entschieden, bietet die App die Freigabe nicht von sich aus an. */
    @Test
    fun nachEinerAnderenEntscheidungWirdNichtsAngeboten() {
        val modell = modell {
            vorschlaege(
                vorschlag(1, VON_HAND, status = "entnommen"),
                vorschlag(2, TITEL_FEHLT, status = "antiquariat"),
                vorschlag(3, VON_HAND, status = "spenden"),
                // Zurückgehalten, von Hand oder wegen eines Grunds.
                vorschlag(4, VON_HAND, status = "zurueckgehalten"),
                vorschlag(5, VON_HAND, gesperrt = true),
            )
        }
        zeige("Noch keine Rückmeldungen.")
        fehlt("Erfundenes Buch")
        regel.runOnUiThread { modell.oeffne(Seite.Buch(id(1))) }
        zeige("liegt am Handy noch nichts vor")
        regel.onNodeWithText("Entscheiden").assertDoesNotExist()
    }

    @Test
    fun beimStatusVerkaufenWirdAngeboten() {
        modell { vorschlaege(vorschlag(1, VON_HAND, status = "verkaufen")) }
        zeige(VON_HAND)
        regel.onNodeWithText("Entscheiden").assertExists()
    }

    /**
     * Die Liste zeigt die Freigabe erst nach dem nächsten Lauf: Bis dahin steht, dass sie unterwegs
     * ist. Meldet der Server das Hindernis danach noch oder wieder, wird erneut angeboten.
     */
    @Test
    fun eineFreigabeUnterwegsWirdNichtNochEinmalAngeboten() {
        val modell = modell { vorschlaege(vorschlag(1, VON_HAND)) }
        zeige(VON_HAND)
        entscheideDochVerkaufen()
        val ereignis = warteAufEreignis("entscheidung_besonders")
        zeige("Freigabe wartet auf den Versand.")
        regel.onNodeWithText("Entscheiden").assertDoesNotExist()

        runBlocking { db.zugriff().aendere(ereignis.copy(zustand = Zustand.GESENDET)) }
        zeige(GESENDET)
        regel.onNodeWithText("Entscheiden").assertDoesNotExist()
        regel.runOnUiThread { modell.oeffne(Seite.Verkauf) }
        zeige("Vorschläge")
        regel.onNodeWithText("Vorschläge").performClick()
        zeige(GESENDET)

        regel.runOnUiThread { modell.oeffne(Seite.Posteingang) }
        runBlocking { db.zugriff().loescheEreignis(ereignis.kennung) }
        zeige("Entscheiden")
        fehlt(GESENDET)
    }

    /** Eine Änderung nach der Freigabe hebt sie auf. */
    @Test
    fun nachEinerKorrekturWirdErneutAngeboten() {
        modell {
            vorschlaege(vorschlag(1, VON_HAND))
            val speicher = app.behaelter.speicher(app.behaelter.einstellungen.sammlung!!.kennung)
            speicher.gib(Eingabe.EntscheidungBesonders(id(1), "doch_verkaufen", emptyList(), null))
            speicher.gib(Eingabe.AngabeKorrigiert(id(1), "verlag", JsonPrimitive("Erfundener Verlag")))
        }
        zeige(VON_HAND)
        zeige("Entscheiden")
        fehlt("Freigabe wartet")
    }

    /** Ein erster Scan hebt die Freigabe nicht auf, eine andere ISBN schon. */
    @Test
    fun einErsterScanNachDerFreigabeHebtSieNichtAuf() {
        modell {
            vorschlaege(vorschlag(1, VON_HAND))
            val speicher = app.behaelter.speicher(app.behaelter.einstellungen.sammlung!!.kennung)
            speicher.gib(Eingabe.EntscheidungBesonders(id(1), "doch_verkaufen", emptyList(), null))
            speicher.gib(Eingabe.IsbnGescannt("9783000000010", id(1)))
            speicher.gib(Eingabe.IsbnGescannt("9783000000010", id(1)))
        }
        zeige("Freigabe wartet auf den Versand.")
        regel.onNodeWithText("Entscheiden").assertDoesNotExist()
    }

    @Test
    fun eineAndereIsbnNachDerFreigabeHebtSieAuf() {
        modell {
            vorschlaege(vorschlag(1, VON_HAND, isbn = "9783000000010", ausScan = true))
            val speicher = app.behaelter.speicher(app.behaelter.einstellungen.sammlung!!.kennung)
            speicher.gib(Eingabe.EntscheidungBesonders(id(1), "doch_verkaufen", emptyList(), null))
            speicher.gib(Eingabe.IsbnGescannt("9783000000027", id(1)))
        }
        zeige("Entscheiden")
        fehlt("Freigabe wartet")
    }

    @Test
    fun dieBuchseiteBietetDieEntscheidungAuchOhneRueckmeldung() {
        modell(Seite.Buch(id(1))) { vorschlaege(vorschlag(1, VON_HAND)) }
        zeige(VON_HAND)
        entscheideDochVerkaufen()
        freigabeOhneArten()
    }

    @Test
    fun sindNichtAlleVorschlaegeAmHandySagtDerPosteingangDas() {
        modell { vorschlaege(vorschlag(1, VON_HAND), weiter = "weiter-1") }
        zeige("Am Handy sind nur die ersten Verkaufsvorschläge. Weitere Bücher mit offenen Fragen können hier fehlen.")
    }

    @Test
    fun sindAlleVorschlaegeDaStehtKeinHinweisDazu() {
        modell { vorschlaege(vorschlag(1, VON_HAND)) }
        zeige(VON_HAND)
        fehlt("Weitere Bücher mit offenen Fragen")
    }

    @Test
    fun dieBuchseiteMitRueckmeldungFuehrtVomHindernisZumTitelfeld() {
        modell(Seite.Buch(id(1))) {
            buch(1, vorgemerkt = false)
            vorschlaege(vorschlag(1, TITEL_FEHLT, titel = null))
        }
        zeige("Ohne Titel lässt sich das Buch nicht einordnen")
        regel.onNodeWithText("Entscheiden").assertExists()
        vonHand { regel.onNode(titelKnopf).performScrollTo().performClick() }
        regel.onNode(hasSetTextAction()).assertExists()
    }

    /** Die Karte „vorgemerkt“ hat den Knopf schon, die Hindernis-Karte zeigt keinen zweiten. */
    @Test
    fun einVorgemerktesBuchHatNurEinenKnopfZumEntscheiden() {
        modell(Seite.Buch(id(1))) {
            buch(1, vorgemerkt = true)
            vorschlaege(vorschlag(1, VON_HAND))
        }
        zeige(VON_HAND)
        regel.onNodeWithText("Entscheiden").assertExists()
    }
}
