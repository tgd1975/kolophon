package io.github.tgd1975.kolophon.erfassung.ui

import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import androidx.activity.enableEdgeToEdge
import androidx.activity.viewModels
import androidx.lifecycle.Lifecycle
import androidx.lifecycle.lifecycleScope
import androidx.lifecycle.repeatOnLifecycle
import io.github.tgd1975.kolophon.erfassung.BuildConfig
import io.github.tgd1975.kolophon.gestaltung.KolophonTheme
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch

class MainActivity : ComponentActivity() {
    private val modell: AppModell by viewModels()

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        enableEdgeToEdge()
        setContent { KolophonTheme { Rahmen(modell) } }
        // Plant auch die Arbeit im Hintergrund und setzt nach einem Neustart fort.
        modell.gleicheAb()
        lifecycleScope.launch {
            repeatOnLifecycle(Lifecycle.State.STARTED) {
                while (true) {
                    modell.laufe()
                    delay(BuildConfig.ABGLEICH_SEKUNDEN * 1000L)
                }
            }
        }
    }
}
