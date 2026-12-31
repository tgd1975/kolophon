package io.github.tgd1975.kolophon.erfassung.ui

import android.Manifest
import android.content.pm.PackageManager
import android.graphics.Bitmap
import android.graphics.BitmapFactory
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.Image
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ColumnScope
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.aspectRatio
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.selection.selectable
import androidx.compose.foundation.selection.selectableGroup
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Button
import androidx.compose.material3.Card
import androidx.compose.material3.FilterChip
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.RadioButton
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.produceState
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.ImageBitmap
import androidx.compose.ui.graphics.asImageBitmap
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.semantics.heading
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.unit.dp
import androidx.core.content.ContextCompat
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.delay
import kotlinx.coroutines.withContext
import io.github.tgd1975.kolophon.erfassung.BuildConfig
import java.io.File

/** Eine Seite, die sich bei großer Schrift scrollen lässt. */
@Composable
fun Blatt(modifier: Modifier = Modifier, inhalt: @Composable ColumnScope.() -> Unit) {
    Column(
        modifier.fillMaxWidth().verticalScroll(rememberScrollState()).padding(16.dp),
        verticalArrangement = Arrangement.spacedBy(12.dp),
        content = inhalt,
    )
}

@Composable
fun Ueberschrift(text: String, modifier: Modifier = Modifier) {
    Text(
        text,
        style = MaterialTheme.typography.titleMedium,
        color = MaterialTheme.colorScheme.primary,
        modifier = modifier.semantics { heading() },
    )
}

@Composable
fun Hinweis(text: String) {
    Text(text, style = MaterialTheme.typography.bodyMedium, color = MaterialTheme.colorScheme.onSurfaceVariant)
}

@Composable
fun Warnung(text: String) {
    Text(text, style = MaterialTheme.typography.bodyMedium, color = MaterialTheme.colorScheme.error)
}

@Composable
fun Karte(modifier: Modifier = Modifier, beiKlick: (() -> Unit)? = null, inhalt: @Composable ColumnScope.() -> Unit) {
    val innen: @Composable ColumnScope.() -> Unit = {
        Column(Modifier.padding(12.dp), verticalArrangement = Arrangement.spacedBy(4.dp), content = inhalt)
    }
    if (beiKlick == null) {
        Card(modifier.fillMaxWidth(), content = innen)
    } else {
        Card(beiKlick, modifier.fillMaxWidth(), content = innen)
    }
}

@Composable
fun GrosserKnopf(text: String, modifier: Modifier = Modifier, aktiv: Boolean = true, beiKlick: () -> Unit) {
    Button(beiKlick, modifier.fillMaxWidth().heightIn(min = 56.dp), enabled = aktiv) {
        Text(text, style = MaterialTheme.typography.titleMedium)
    }
}

/** Knöpfe nebeneinander, bei großer Schrift untereinander. */
@OptIn(ExperimentalLayoutApi::class)
@Composable
fun Reihe(modifier: Modifier = Modifier, inhalt: @Composable () -> Unit) {
    FlowRow(
        modifier.fillMaxWidth(),
        horizontalArrangement = Arrangement.spacedBy(8.dp),
        verticalArrangement = Arrangement.spacedBy(4.dp),
    ) { inhalt() }
}

/** Genau eines aus mehreren. */
@Composable
fun Auswahl(
    werte: List<String>,
    gewaehlt: String?,
    text: (String) -> String,
    gesperrt: Set<String> = emptySet(),
    beiWahl: (String) -> Unit,
) {
    Column(Modifier.selectableGroup()) {
        for (wert in werte) {
            Row(
                Modifier
                    .fillMaxWidth()
                    .heightIn(min = 48.dp)
                    .selectable(wert == gewaehlt, wert !in gesperrt, Role.RadioButton) { beiWahl(wert) },
                verticalAlignment = Alignment.CenterVertically,
                horizontalArrangement = Arrangement.spacedBy(8.dp),
            ) {
                RadioButton(wert == gewaehlt, onClick = null, enabled = wert !in gesperrt)
                Text(
                    text(wert),
                    color = if (wert in gesperrt) {
                        MaterialTheme.colorScheme.onSurface.copy(alpha = 0.38f)
                    } else {
                        MaterialTheme.colorScheme.onSurface
                    },
                )
            }
        }
    }
}

@Composable
fun Marken(werte: List<String>, gewaehlt: String?, text: (String) -> String, beiWahl: (String) -> Unit) {
    Reihe {
        for (wert in werte) {
            FilterChip(wert == gewaehlt, { beiWahl(wert) }, { Text(text(wert)) })
        }
    }
}

@Composable
fun Frage(
    titel: String,
    /** null: Die Wahl im Inhalt führt weiter. */
    bestaetigen: String?,
    beiAbbruch: () -> Unit,
    beiJa: () -> Unit,
    jaMoeglich: Boolean = true,
    inhalt: @Composable ColumnScope.() -> Unit,
) {
    AlertDialog(
        onDismissRequest = beiAbbruch,
        title = { Text(titel) },
        text = {
            Column(
                Modifier.verticalScroll(rememberScrollState()),
                verticalArrangement = Arrangement.spacedBy(8.dp),
                content = inhalt,
            )
        },
        confirmButton = { bestaetigen?.let { TextButton(beiJa, enabled = jaMoeglich) { Text(it) } } },
        dismissButton = { TextButton(beiAbbruch) { Text("Abbrechen") } },
    )
}

/** Zeigt den Inhalt erst mit der Erlaubnis für die Kamera. */
@Composable
fun MitKamera(modifier: Modifier = Modifier, inhalt: @Composable () -> Unit) {
    val context = LocalContext.current
    var erlaubt by remember {
        mutableStateOf(
            ContextCompat.checkSelfPermission(context, Manifest.permission.CAMERA) == PackageManager.PERMISSION_GRANTED,
        )
    }
    val frage = rememberLauncherForActivityResult(ActivityResultContracts.RequestPermission()) { erlaubt = it }
    LaunchedEffect(Unit) { if (!erlaubt) frage.launch(Manifest.permission.CAMERA) }
    Box(modifier, contentAlignment = Alignment.Center) {
        if (erlaubt) {
            inhalt()
        } else {
            Column(Modifier.padding(16.dp), horizontalAlignment = Alignment.CenterHorizontally) {
                Text("Die App braucht die Kamera. Die Erlaubnis lässt sich auch in den Einstellungen geben.")
                Button({ frage.launch(Manifest.permission.CAMERA) }) { Text("Kamera erlauben") }
            }
        }
    }
}

/** Größer wird kein Bild geladen: Riesige Maße können in wenigen Bytes stecken. */
internal const val KANTE_MAX = BuildConfig.FOTO_KANTE

/**
 * Liest zuerst nur die Maße und lädt dann verkleinert, bis keine Kante länger ist als kante.
 * null, wenn es kein Bild ist oder der Speicher dafür nicht reicht.
 */
internal fun dekodiere(
    datei: File,
    kante: Int = KANTE_MAX,
    lade: (String, BitmapFactory.Options) -> Bitmap? = BitmapFactory::decodeFile,
): ImageBitmap? {
    if (!datei.exists()) return null
    val optionen = BitmapFactory.Options().apply { inJustDecodeBounds = true }
    lade(datei.path, optionen)
    if (optionen.outWidth <= 0 || optionen.outHeight <= 0) return null
    var teiler = 1
    while (maxOf(optionen.outWidth, optionen.outHeight) / teiler > kante) teiler *= 2
    optionen.inJustDecodeBounds = false
    optionen.inSampleSize = teiler
    return try {
        lade(datei.path, optionen)?.asImageBitmap()
    } catch (_: OutOfMemoryError) {
        null
    }
}

/** Ein Bild aus dem Speicher der App; klein gezeigt wird es auch klein geladen. */
@Composable
fun DateiBild(
    pfad: String,
    beschreibung: String,
    modifier: Modifier = Modifier,
    kante: Int = BuildConfig.VORSCHAU_KANTE,
) {
    val bild by produceState<ImageBitmap?>(null, pfad, kante) {
        value = withContext(Dispatchers.IO) { dekodiere(File(pfad), kante) }
    }
    bild?.let { Image(it, beschreibung, modifier, contentScale = ContentScale.Fit) }
}

/** Ein Bild des Servers, etwa ein Buchrücken. Der Abgleich holt es; hier wird nur am Handy gelesen. */
@Composable
fun ServerBild(modell: AppModell, sha256: String, beschreibung: String, modifier: Modifier = Modifier) {
    val bild by produceState<ImageBitmap?>(null, sha256) {
        value = withContext(Dispatchers.IO) {
            val datei = modell.dateien.vomServer(sha256, "klein")
            // Kommt das Bild erst mit dem laufenden Abgleich, erscheint es gleich danach.
            while (!datei.exists()) delay(1_000)
            dekodiere(datei, BuildConfig.VORSCHAU_KANTE)
        }
    }
    bild?.let { Image(it, beschreibung, modifier, contentScale = ContentScale.Fit) }
}

object Tastatur {
    val ZAHL = KeyboardOptions(keyboardType = KeyboardType.Number)
}

/** Breite durch Höhe eines Bilds am Handy, ohne es zu laden. */
fun seitenverhaeltnis(pfad: String): Float {
    val masse = BitmapFactory.Options().apply { inJustDecodeBounds = true }
    BitmapFactory.decodeFile(pfad, masse)
    return if (masse.outWidth > 0 && masse.outHeight > 0) masse.outWidth.toFloat() / masse.outHeight else 4f / 3f
}

fun Modifier.seitenverhaeltnisVon(verhaeltnis: Float) = aspectRatio(verhaeltnis)
