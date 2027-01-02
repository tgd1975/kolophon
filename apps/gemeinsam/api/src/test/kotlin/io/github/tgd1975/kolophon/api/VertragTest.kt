package io.github.tgd1975.kolophon.api

import io.github.tgd1975.kolophon.api.test.Vertrag
import kotlinx.serialization.KSerializer
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.JsonElement
import kotlinx.serialization.json.JsonNull
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.jsonArray
import kotlinx.serialization.json.jsonObject
import kotlinx.serialization.json.jsonPrimitive
import kotlinx.serialization.serializer
import org.junit.Assert.assertFalse
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test
import java.io.File

class BeispieleLesenTest {
    private val koerper: Map<String, KSerializer<*>> = mapOf(
        "Info" to serializer<Info>(),
        "AufnahmeAnlegen" to serializer<AufnahmeAnlegen>(),
        "AufnahmeStand" to serializer<AufnahmeStand>(),
        "BildStand" to serializer<BildStand>(),
        "AufnahmeAbschluss" to serializer<AufnahmeAbschluss>(),
        "Rueckmeldungen" to serializer<Rueckmeldungen>(),
        "Aenderungen" to serializer<Aenderungen>(),
        "EreignisAntwort" to serializer<EreignisAntwort>(),
        "VerkaufsVorschlaege" to serializer<VerkaufsVorschlaege>(),
        "IsbnListen" to serializer<IsbnListen>(),
        "Besondere" to serializer<Besondere>(),
        "Fehler" to serializer<Fehler>(),
    )

    /** Kennzahlen und den Regalplan zeigt die App nicht, EreignisStapel schickt sie nur. */
    private val ungenutzt = setOf("Kennzahlen", "EreignisStapel", "Regale")

    @Test
    fun alleBeispieleDerApiLassenSichLesen() {
        val dateien = Vertrag.beispiele("gueltig", "api")
        assertTrue(dateien.size > 20)
        for (datei in dateien) {
            val name = datei.name.removeSuffix(".json").substringBefore("--")
            if (name in ungenutzt) continue
            val leser = requireNotNull(koerper[name]) { "kein Typ für $name" }
            VertragJson.decodeFromString(leser, datei.readText())
        }
    }

    @Test
    fun datenDerRueckmeldungenUndAenderungenLassenSichLesen() {
        val meldungen = VertragJson.decodeFromString<Rueckmeldungen>(Vertrag.beispiel("api/Rueckmeldungen.json"))
        for (eintrag in meldungen.eintraege.filterNot { it.geloescht }) {
            val daten = requireNotNull(eintrag.daten)
            when (eintrag.art) {
                "foto" -> VertragJson.decodeFromJsonElement(serializer<FotoMeldung>(), daten)
                "boden" -> VertragJson.decodeFromJsonElement(serializer<BodenMeldung>(), daten)
                "kasten" -> VertragJson.decodeFromJsonElement(serializer<KastenMeldung>(), daten)
                "buch" -> VertragJson.decodeFromJsonElement(serializer<BuchMeldung>(), daten)
                "vormerkung" -> VertragJson.decodeFromJsonElement(serializer<VormerkungsMeldung>(), daten)
            }
        }
        val aenderungen = VertragJson.decodeFromString<Aenderungen>(Vertrag.beispiel("api/Aenderungen.json"))
        for (eintrag in aenderungen.eintraege.filterNot { it.geloescht }) {
            val daten = requireNotNull(eintrag.daten)
            when (eintrag.art) {
                "ausgabe" -> VertragJson.decodeFromJsonElement(serializer<Ausgabe>(), daten)
                "exemplar" -> VertragJson.decodeFromJsonElement(serializer<Exemplar>(), daten)
            }
        }
    }

    @Test
    fun umstellungenUndUmstellfragenLassenSichLesen() {
        val beispiel = Vertrag.beispiel("api/Rueckmeldungen--umgestellt.json")
        val eintraege = VertragJson.decodeFromString<Rueckmeldungen>(beispiel).eintraege.filterNot { it.geloescht }
        val umgestellt = eintraege.filter { it.art == "buch" }
            .map { VertragJson.decodeFromJsonElement(serializer<BuchMeldung>(), it.daten!!).umgestellt!! }
        assertEquals(listOf("passt", "unklar", "unklar"), umgestellt.map { it.vergleich })
        assertEquals("R1-A", umgestellt.first().von.kasten)
        assertEquals("R1-B", umgestellt.first().nach.kasten)
        assertEquals(null, umgestellt.last().ruecken_bild_nachher)
        val fragen = eintraege.filter { it.art == "umstellfrage" }
            .map { VertragJson.decodeFromJsonElement(serializer<UmstellfrageMeldung>(), it.daten!!) }
        assertEquals(listOf("mehrere_passen", "wohnung_unbekannt"), fragen.map { it.grund })
        assertEquals(listOf(2, 1), fragen.map { it.kandidaten.size })
    }

    @Test
    fun unbekannteFelderUndWerteStoerenNicht() {
        val text = """{"aufnahme":"00000000-0000-4000-8000-000000000001","art":"neu","stand":"anders",
            "bilder":[],"zusatz":{"a":1}}"""
        assertEquals("neu", VertragJson.decodeFromString<AufnahmeStand>(text).art)
    }

    @Test
    fun beispielEreignisseLassenSichLesenUndBleibenGueltig() {
        for (datei in Vertrag.beispiele("gueltig", "ereignisse")) {
            val ereignis = VertragJson.decodeFromString<Ereignis>(datei.readText())
            val wieder = VertragJson.encodeToString(Ereignis.serializer(), ereignis)
            assertEquals(datei.name, emptyList<String>(), Vertrag.fehler("ereignisse/ereignis", wieder))
        }
    }

    /** T18: Die festen Werte in Werte.kt sind die des Vertrags, in seiner Reihenfolge. */
    @Test
    fun festeWerteStimmenMitDenSchemasUeberein() {
        fun lies(datei: String) = Json.parseToJsonElement(File(Vertrag.wurzel, datei).readText()).jsonObject
        fun JsonElement.unter(vararg weg: String) = weg.fold(this) { knoten, name -> knoten.jsonObject.getValue(name) }
        fun JsonElement.werte() = jsonArray.map { it.jsonPrimitive.content }
        val gemeinsam = lies("gemeinsam.schema.json").unter("\$defs")
        fun aufzaehlung(name: String) = gemeinsam.unter(name, "enum").werte()
        assertEquals(aufzaehlung("Seite"), Werte.SEITEN)
        assertEquals(aufzaehlung("Status"), Werte.STATUS)
        assertEquals(aufzaehlung("WertArt"), Werte.WERTARTEN)
        assertEquals(aufzaehlung("Entscheidung"), Werte.ENTSCHEIDUNGEN)
        val ereignisse = lies("ereignisse/ereignis.schema.json").unter("\$defs")
        assertEquals(ereignisse.unter("angabe_korrigiert", "properties", "feld", "enum").werte(), Werte.FELDER)
        assertEquals(
            lies("api/schema.json").unter("\$defs", "EreignisGrundEndgueltig", "enum").werte().toSet(),
            Werte.GRUENDE_ENDGUELTIG,
        )
        assertEquals(lies("api/schema.json").unter("\$defs", "Hindernis", "enum").werte(), Werte.HINDERNISSE)
        fun muster(name: String) = gemeinsam.unter(name, "pattern").jsonPrimitive.content
        fun Regex.verankert() = "^$pattern\$"
        assertEquals(muster("Code"), Werte.CODE.verankert())
        assertEquals(muster("SammlungKennung"), Werte.SAMMLUNG.verankert())
        assertEquals(muster("Sprache"), Werte.SPRACHE.verankert())
        assertEquals(muster("Barcode"), Werte.BARCODE.verankert())
        assertEquals(gemeinsam.unter("Text", "maxLength").jsonPrimitive.content, "${Werte.TEXT_MAX}")
        assertEquals(gemeinsam.unter("LangerTextOderLeer", "maxLength").jsonPrimitive.content, "${Werte.LANGTEXT_MAX}")
    }

    /** R1: `naechster_boden` steht nur im Körper, wenn es zutrifft. */
    @Test
    fun naechsterBodenNurWennEsZutrifft() {
        val ohne = BildAngabe("b", "s", "2030-01-01T00:00:00Z")
        assertFalse("naechster_boden" in VertragJson.encodeToString(BildAngabe.serializer(), ohne))
        val mit = VertragJson.encodeToString(BildAngabe.serializer(), ohne.copy(naechster_boden = true))
        assertTrue("\"naechster_boden\":true" in mit)
    }
}

class ErzeugteKoerperTest {
    private val buch = "00000000-0000-4000-8000-000000000001"
    private val ausgabe = "00000000-0000-4000-8000-000000000002"
    private val bild = "00000000-0000-4000-8000-000000000003"
    private val standort = Standort(kasten = "K03", boden = "B2")

    private fun pruefe(eingabe: Eingabe) {
        val ereignis = Ereignis(
            "00000000-0000-4000-8000-000000000010", "00000000-0000-4000-8000-000000000011",
            Zeit.text(1_700_000_000_123), "probe-a", eingabe.art, eingabe.daten(),
        )
        val json = VertragJson.encodeToString(Ereignis.serializer(), ereignis)
        assertEquals("$eingabe", emptyList<String>(), Vertrag.fehler("ereignisse/ereignis", json))
    }

    @Test
    fun jedeEreignisartBestehtDasSchema() {
        val alle = listOf(
            Eingabe.AusgabeBestaetigt(buch, ausgabe),
            Eingabe.AngabeKorrigiert(buch, "titel", JsonPrimitive("Ein erfundener Titel")),
            Eingabe.AngabeKorrigiert(buch, "titel", JsonNull),
            Eingabe.AngabeKorrigiert(buch, "autoren", JsonArray(listOf(JsonPrimitive("Erfundene Autorin")))),
            Eingabe.AngabeKorrigiert(buch, "autoren", JsonArray(emptyList())),
            Eingabe.AngabeKorrigiert(buch, "erscheinungsjahr", JsonPrimitive(1987)),
            Eingabe.AngabeKorrigiert(buch, "isbn", JsonNull),
            Eingabe.AngabeKorrigiert(buch, "signiert", JsonPrimitive(true)),
            Eingabe.IsbnGescannt("9783000000010", exemplar = buch),
            Eingabe.IsbnGescannt("9783000000010", standort = standort),
            Eingabe.Freigegeben("K03", "B2", listOf(Eingabe.Gesehen(buch, ausgabe), Eingabe.Gesehen(bild, null))),
            Eingabe.Freigegeben("K03", null, emptyList()),
            Eingabe.Vorgemerkt(exemplar = buch),
            Eingabe.Vorgemerkt(bild = bild, punkt = Punkt(0.25, 1.0), artDesWerts = "persoenlich", grund = "Widmung"),
            Eingabe.Vorgemerkt(bild = bild),
            Eingabe.EntscheidungBesonders(buch, "doch_verkaufen", listOf("selten", "geld")),
            Eingabe.EntscheidungBesonders(buch, "behalten", listOf("persoenlich"), notiz = "von der Tante"),
            Eingabe.StatusGeaendert(buch, "entnommen"),
            Eingabe.StandortGeaendert(buch, standort),
            Eingabe.AnkaufGemeldet(buch, false),
            Eingabe.PaketZugeordnet(buch, "P1"),
            Eingabe.PaketZugeordnet(buch, null),
            Eingabe.DochZweiBuecher(ausgabe),
            Eingabe.UmstellungGeklaert(ausgabe, buch),
            Eingabe.UmstellungGeklaert(ausgabe, null),
        )
        assertEquals(12, alle.map { it.art }.toSet().size)
        alle.forEach(::pruefe)
    }

    @Test
    fun aufnahmeKoerperBestehenDasSchema() {
        val anlegen = AufnahmeAnlegen(buch, "probe-a", ausgabe, "regalfoto", standort, Zeit.text(1_000))
        val nachscan = anlegen.copy(art = "buch", standort = Standort("K03"), exemplar = bild)
        for (koerper in listOf(anlegen, nachscan)) {
            val json = VertragJson.encodeToString(AufnahmeAnlegen.serializer(), koerper)
            assertEquals(emptyList<String>(), Vertrag.fehler("api/AufnahmeAnlegen", json))
        }
        val abschluss = AufnahmeAbschluss(
            1, listOf(BildAngabe(bild, "a".repeat(64), Zeit.text(2_000), "rueckseite", "9783000000010")),
            Zeit.text(3_000),
        )
        val json = VertragJson.encodeToString(AufnahmeAbschluss.serializer(), abschluss)
        assertEquals(emptyList<String>(), Vertrag.fehler("api/AufnahmeAbschluss", json))
    }

    /** contracts/README.md, „Aufnahme": `naechster_boden` je Bild, freiwillig und wahr oder falsch. */
    @Test
    fun abschlussMitNaechstemBodenBestehtDasSchema() {
        fun abschluss(zweites: BildAngabe) = VertragJson.encodeToString(
            AufnahmeAbschluss.serializer(),
            AufnahmeAbschluss(
                2,
                listOf(BildAngabe(bild, "a".repeat(64), Zeit.text(2_000)), zweites),
                Zeit.text(3_000),
            ),
        )
        val zweites = BildAngabe(ausgabe, "b".repeat(64), Zeit.text(2_500), naechster_boden = true)
        val json = abschluss(zweites)
        assertTrue("\"naechster_boden\":true" in json)
        assertEquals(emptyList<String>(), Vertrag.fehler("api/AufnahmeAbschluss", json))
        // Gegenprobe: Das Schema kennt das Feld und prüft seinen Typ.
        val falsch = json.replace("\"naechster_boden\":true", "\"naechster_boden\":\"ja\"")
        assertTrue(Vertrag.fehler("api/AufnahmeAbschluss", falsch).isNotEmpty())
    }

    @Test
    fun derPrueferSelbstLehntFalschesAb() {
        assertTrue(Vertrag.fehler("api/AufnahmeAnlegen", """{"aufnahme":"x"}""").isNotEmpty())
        val mitUmbruch = """{"kasten":"K03\n"}"""
        assertTrue(Vertrag.fehler("gemeinsam/Standort", mitUmbruch).isNotEmpty())
    }
}
