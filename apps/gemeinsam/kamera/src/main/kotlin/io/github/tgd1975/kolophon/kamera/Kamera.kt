package io.github.tgd1975.kolophon.kamera

import kotlinx.coroutines.suspendCancellableCoroutine
import android.util.Size
import androidx.camera.core.CameraSelector
import androidx.camera.core.ImageAnalysis
import androidx.camera.core.ImageCapture
import androidx.camera.core.ImageCaptureException
import androidx.camera.core.ImageProxy
import androidx.camera.core.Preview
import androidx.camera.core.resolutionselector.ResolutionSelector
import androidx.camera.core.resolutionselector.ResolutionStrategy
import androidx.camera.lifecycle.ProcessCameraProvider
import androidx.camera.view.PreviewView
import androidx.compose.runtime.Composable
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberUpdatedState
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.viewinterop.AndroidView
import androidx.core.content.ContextCompat
import androidx.lifecycle.compose.LocalLifecycleOwner
import java.util.concurrent.Executor
import java.util.concurrent.Executors
import kotlin.coroutines.resume
import kotlin.coroutines.resumeWithException

/** Das Bild der Kamera, wie es kommt; drehung in Grad im Uhrzeigersinn bis aufrecht. */
class Kamerabild(val jpeg: ByteArray, val drehung: Int)

/** Der Auslöser zu einer Vorschau. */
class Ausloeser {
    internal val aufnahme: ImageCapture = ImageCapture.Builder()
        .setCaptureMode(ImageCapture.CAPTURE_MODE_MINIMIZE_LATENCY)
        .setJpegQuality(95)
        .setResolutionSelector(
            ResolutionSelector.Builder()
                .setResolutionStrategy(ResolutionStrategy.HIGHEST_AVAILABLE_STRATEGY)
                .build(),
        )
        .build()

    /** Abbrechbar: Wer nicht mehr wartet, bekommt nichts; ein Bild, das doch noch kommt, verfällt. */
    suspend fun loeseAus(): Kamerabild = suspendCancellableCoroutine { weiter ->
        aufnahme.takePicture(
            DIREKT,
            object : ImageCapture.OnImageCapturedCallback() {
                override fun onCaptureSuccess(image: ImageProxy) {
                    image.use {
                        val puffer = it.planes[0].buffer
                        val bytes = ByteArray(puffer.remaining())
                        puffer.get(bytes)
                        weiter.resume(Kamerabild(bytes, it.imageInfo.rotationDegrees))
                    }
                }

                override fun onError(exception: ImageCaptureException) = weiter.resumeWithException(exception)
            },
        )
    }

    private companion object {
        val DIREKT = Executor { it.run() }
    }
}

/**
 * Vorschau der hinteren Kamera. Mit ausloeser lassen sich Bilder aufnehmen, mit codes werden
 * Codes im Live-Bild gelesen.
 */
@Composable
fun Kameravorschau(
    modifier: Modifier = Modifier,
    ausloeser: Ausloeser? = null,
    codes: Codeart? = null,
    beiCode: (String) -> Unit = {},
    beiFehler: () -> Unit = {},
) {
    val context = LocalContext.current
    val besitzer = LocalLifecycleOwner.current
    val gefunden by rememberUpdatedState(beiCode)
    val gescheitert by rememberUpdatedState(beiFehler)
    val ansicht = remember { PreviewView(context).apply { scaleType = PreviewView.ScaleType.FIT_CENTER } }

    DisposableEffect(besitzer, ausloeser, codes) {
        val hintergrund = Executors.newSingleThreadExecutor()
        val haupt = ContextCompat.getMainExecutor(context)
        val anbieter = ProcessCameraProvider.getInstance(context)
        var gebunden: ProcessCameraProvider? = null
        var vorbei = false
        anbieter.addListener({
            if (vorbei) return@addListener
            try {
                val kamera = anbieter.get()
                val vorschau = Preview.Builder().build().apply { surfaceProvider = ansicht.surfaceProvider }
                val zwecke = listOfNotNull(vorschau, ausloeser?.aufnahme, codes?.let { analyse(it, hintergrund) { text ->
                    haupt.execute { if (!vorbei) gefunden(text) }
                } })
                kamera.unbindAll()
                kamera.bindToLifecycle(besitzer, CameraSelector.DEFAULT_BACK_CAMERA, *zwecke.toTypedArray())
                gebunden = kamera
            } catch (_: Exception) {
                // Keine Kamera oder sie ist belegt: Die Eingabe von Hand bleibt möglich.
                gescheitert()
            }
        }, haupt)
        onDispose {
            vorbei = true
            gebunden?.unbindAll()
            hintergrund.shutdown()
        }
    }
    AndroidView(factory = { ansicht }, modifier = modifier)
}

private fun analyse(art: Codeart, executor: Executor, beiCode: (String) -> Unit): ImageAnalysis {
    val leser = BarcodeLeser(art)
    val auswahl = ResolutionSelector.Builder()
        .setResolutionStrategy(
            ResolutionStrategy(Size(1280, 960), ResolutionStrategy.FALLBACK_RULE_CLOSEST_HIGHER_THEN_LOWER),
        )
        .build()
    return ImageAnalysis.Builder().setResolutionSelector(auswahl).build().apply {
        setAnalyzer(executor) { bild ->
            bild.use {
                val ebene = it.planes[0]
                val hell = ByteArray(it.width * it.height)
                val puffer = ebene.buffer
                // Zeilen können länger sein als das Bild breit ist.
                for (y in 0 until it.height) {
                    puffer.position(y * ebene.rowStride)
                    puffer.get(hell, y * it.width, it.width)
                }
                leser.lese(hell, it.width, it.height)?.let(beiCode)
            }
        }
    }
}
