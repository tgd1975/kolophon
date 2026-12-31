package io.github.tgd1975.kolophon.erfassung.daten

import android.content.SharedPreferences
import androidx.core.content.edit
import io.github.tgd1975.kolophon.api.Sammlung
import io.github.tgd1975.kolophon.api.Serveradresse
import io.github.tgd1975.kolophon.api.Standort
import io.github.tgd1975.kolophon.api.VertragJson
import java.util.UUID

/** Adresse, Geräteschlüssel, Gerät, aktive Sammlung und aktueller Standort. */
class Einstellungen(private val werte: SharedPreferences, private val tresor: Tresor) {
    /** Erzeugt die App beim ersten Start und behält sie. */
    val geraet: String
        get() = werte.getString(GERAET, null)
            ?: UUID.randomUUID().toString().also { werte.edit(commit = true) { putString(GERAET, it) } }

    val adresse: Serveradresse? get() = werte.getString(ADRESSE, null)?.let(Serveradresse::lese)

    /** null ohne Schlüssel für genau die eingestellte Adresse. */
    fun schluessel(): String? = zugang()?.second

    /** Adresse und Schlüssel aus einer Lesung der Adresse, damit nie ein Schlüssel an eine andere geht. */
    fun zugang(): Pair<Serveradresse, String>? {
        val ziel = adresse ?: return null
        val schluessel = werte.getString(SCHLUESSEL, null)?.let { tresor.oeffne(it, ziel.text) } ?: return null
        return ziel to schluessel
    }

    val sammlung: Sammlung?
        get() = werte.getString(SAMMLUNG, null)?.let { VertragJson.decodeFromString(Sammlung.serializer(), it) }

    var standort: Standort?
        get() = werte.getString(STANDORT, null)?.let { VertragJson.decodeFromString(Standort.serializer(), it) }
        set(wert) = werte.edit(commit = true) {
            putString(STANDORT, wert?.let { VertragJson.encodeToString(Standort.serializer(), it) })
        }

    /** Speichert eine geprüfte Verbindung. */
    fun verbinde(adresse: Serveradresse, schluessel: String, sammlung: Sammlung) {
        val andereSammlung = this.sammlung?.kennung != sammlung.kennung
        werte.edit(commit = true) {
            putString(ADRESSE, adresse.text)
            putString(SCHLUESSEL, tresor.verschliesse(schluessel, adresse.text))
            putString(SAMMLUNG, VertragJson.encodeToString(Sammlung.serializer(), sammlung))
            // Ein Standort gehört zu seiner Sammlung.
            if (andereSammlung) remove(STANDORT)
        }
    }

    /** Eine andere Adresse löscht den Schlüssel. */
    fun setzeAdresse(neu: Serveradresse) {
        if (neu == adresse) return
        werte.edit(commit = true) {
            putString(ADRESSE, neu.text)
            remove(SCHLUESSEL)
        }
    }

    private companion object {
        const val GERAET = "geraet"
        const val ADRESSE = "adresse"
        const val SCHLUESSEL = "schluessel_verschlossen"
        const val SAMMLUNG = "sammlung"
        const val STANDORT = "standort"
    }
}
