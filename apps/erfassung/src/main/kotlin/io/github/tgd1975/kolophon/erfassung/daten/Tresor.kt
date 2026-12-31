package io.github.tgd1975.kolophon.erfassung.daten

import android.security.keystore.KeyGenParameterSpec
import android.security.keystore.KeyProperties
import java.security.GeneralSecurityException
import java.security.KeyStore
import java.util.Base64
import javax.crypto.Cipher
import javax.crypto.KeyGenerator
import javax.crypto.SecretKey
import javax.crypto.spec.GCMParameterSpec

/** Verschlüsselt den Geräteschlüssel. zusatz wird mitgeprüft, ohne ihn lässt sich nichts öffnen. */
class Tresor(private val schluessel: () -> SecretKey) {
    fun verschliesse(klar: String, zusatz: String): String {
        val verfahren = Cipher.getInstance(VERFAHREN)
        // Den Anfangswert wählt der Anbieter; der Keystore verlangt das so.
        verfahren.init(Cipher.ENCRYPT_MODE, schluessel())
        verfahren.updateAAD(zusatz.toByteArray())
        val geheim = verfahren.doFinal(klar.toByteArray())
        return Base64.getEncoder().encodeToString(verfahren.iv + geheim)
    }

    /** null, wenn der Wert zu einem anderen Zusatz oder Schlüssel gehört oder verändert wurde. */
    fun oeffne(verschlossen: String, zusatz: String): String? = try {
        val bytes = Base64.getDecoder().decode(verschlossen)
        val verfahren = Cipher.getInstance(VERFAHREN)
        verfahren.init(Cipher.DECRYPT_MODE, schluessel(), GCMParameterSpec(128, bytes, 0, IV_LAENGE))
        verfahren.updateAAD(zusatz.toByteArray())
        verfahren.doFinal(bytes, IV_LAENGE, bytes.size - IV_LAENGE).decodeToString()
    } catch (_: GeneralSecurityException) {
        null
    } catch (_: IllegalArgumentException) {
        null
    }

    companion object {
        private const val NAME = "kolophon-geraeteschluessel"
        private const val VERFAHREN = "AES/GCM/NoPadding"
        private const val IV_LAENGE = 12

        /** Der Schlüssel liegt im Android Keystore und verlässt das Gerät nie. */
        fun imGeraet() = Tresor {
            val speicher = KeyStore.getInstance("AndroidKeyStore").apply { load(null) }
            (speicher.getKey(NAME, null) as SecretKey?) ?: KeyGenerator
                .getInstance(KeyProperties.KEY_ALGORITHM_AES, "AndroidKeyStore")
                .apply {
                    init(
                        KeyGenParameterSpec.Builder(
                            NAME,
                            KeyProperties.PURPOSE_ENCRYPT or KeyProperties.PURPOSE_DECRYPT,
                        )
                            .setBlockModes(KeyProperties.BLOCK_MODE_GCM)
                            .setEncryptionPaddings(KeyProperties.ENCRYPTION_PADDING_NONE)
                            .setKeySize(256)
                            .build(),
                    )
                }
                .generateKey()
        }
    }
}
