package io.github.tgd1975.kolophon.api.test

import com.fasterxml.jackson.databind.JsonNode
import com.fasterxml.jackson.databind.ObjectMapper
import com.networknt.schema.JsonSchema
import com.networknt.schema.JsonSchemaFactory
import com.networknt.schema.SchemaLocation
import com.networknt.schema.SpecVersion
import java.io.File

/**
 * Prüft Körper gegen die Schemas aus contracts/, wie kolophon_contracts in Python: gleiche Namen
 * ("api/Info", "ereignisse/ereignis") und kein Zeilenumbruch am Ende eines Texts.
 */
object Vertrag {
    val wurzel = File(requireNotNull(System.getProperty("kolophon.vertrag")) { "kolophon.vertrag fehlt" })
    private const val BASIS = "https://kolophon.invalid/"
    private val mapper = ObjectMapper()
    private val fabrik = JsonSchemaFactory.getInstance(SpecVersion.VersionFlag.V202012) { bauer ->
        bauer.schemaMappers { it.mapPrefix(BASIS, wurzel.toURI().toString()) }
    }
    private val schemas = HashMap<String, JsonSchema>()

    private fun schema(name: String): JsonSchema = synchronized(schemas) {
        schemas.getOrPut(name) {
            val (gruppe, rest) = name.split("/", limit = 2)
            val adresse = when (gruppe) {
                "api" -> "${BASIS}api/schema.json#/\$defs/$rest"
                "gemeinsam" -> "${BASIS}gemeinsam.schema.json#/\$defs/$rest"
                else -> "$BASIS$gruppe/$rest.schema.json"
            }
            fabrik.getSchema(SchemaLocation.of(adresse))
        }
    }

    /** Leer, wenn die Daten passen. Die Meldungen nennen nur Stellen und Regeln. */
    fun fehler(name: String, json: String): List<String> {
        val baum = mapper.readTree(json)
        val vomSchema = schema(name).validate(baum).map { it.message }
        return vomSchema + umbrueche(baum, "$")
    }

    private fun umbrueche(knoten: JsonNode, stelle: String): List<String> = when {
        knoten.isTextual && knoten.asText().endsWith("\n") -> listOf("$stelle endet mit Zeilenumbruch")
        knoten.isArray -> knoten.flatMapIndexed { i, kind -> umbrueche(kind, "$stelle[$i]") }
        knoten.isObject -> knoten.properties().flatMap { umbrueche(it.value, "$stelle.${it.key}") }
        else -> emptyList()
    }

    fun beispiele(art: String, gruppe: String): List<File> =
        File(wurzel, "beispiele/$art/$gruppe").listFiles { f -> f.name.endsWith(".json") }!!.sortedBy { it.name }

    fun beispiel(pfad: String): String = File(wurzel, "beispiele/gueltig/$pfad").readText()
}
