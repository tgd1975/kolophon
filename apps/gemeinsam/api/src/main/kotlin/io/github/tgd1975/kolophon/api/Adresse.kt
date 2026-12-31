package io.github.tgd1975.kolophon.api

import java.net.URI
import java.net.URISyntaxException

/**
 * Geprüfte und vereinheitlichte Adresse des Backends samt Basispfad, ohne Schrägstrich am Ende.
 * Unverschlüsselt geht nur zu 127.0.0.1 (USB, adb reverse), sonst nur HTTPS. Dieselbe Regel steht
 * in der network_security_config der App, damit auch Android sie durchsetzt.
 */
@JvmInline
value class Serveradresse private constructor(val text: String) {
    /** Die Adresse ist der eigene Anschluss über USB (adb reverse). */
    val ueberUsb: Boolean get() = URI(text).host == EIGENER_ANSCHLUSS

    companion object {
        private const val EIGENER_ANSCHLUSS = "127.0.0.1"

        /** null, wenn die Eingabe keine erlaubte Adresse ist. */
        fun lese(eingabe: String): Serveradresse? {
            val uri = try {
                URI(eingabe.trim())
            } catch (_: URISyntaxException) {
                return null
            }
            val schema = uri.scheme?.lowercase() ?: return null
            val host = uri.host?.lowercase()?.takeIf { it.isNotEmpty() } ?: return null
            if (uri.rawUserInfo != null || uri.rawQuery != null || uri.rawFragment != null) return null
            val erlaubt = schema == "https" || (schema == "http" && host == EIGENER_ANSCHLUSS)
            if (!erlaubt || uri.port > 65_535) return null
            val pfad = uri.rawPath.orEmpty().trimEnd('/')
            if (pfad.isNotEmpty() && pfad.split('/').drop(1).any { it.isEmpty() || it == "." || it == ".." }) {
                return null
            }
            val standard = if (schema == "https") 443 else 80
            val port = if (uri.port == -1 || uri.port == standard) "" else ":${uri.port}"
            return Serveradresse("$schema://$host$port$pfad")
        }
    }
}
