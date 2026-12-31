package io.github.tgd1975.kolophon.erfassung.ui

import androidx.activity.compose.BackHandler
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.WindowInsets
import androidx.compose.foundation.layout.consumeWindowInsets
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.imePadding
import androidx.compose.foundation.layout.padding
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.filled.ArrowBack
import androidx.compose.material.icons.automirrored.filled.List
import androidx.compose.material.icons.filled.Add
import androidx.compose.material.icons.filled.MailOutline
import androidx.compose.material.icons.filled.Settings
import androidx.compose.material.icons.filled.ShoppingCart
import androidx.compose.material3.Badge
import androidx.compose.material3.BadgedBox
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.NavigationBar
import androidx.compose.material3.NavigationBarItem
import androidx.compose.material3.Scaffold
import androidx.compose.material3.Text
import androidx.compose.material3.TopAppBar
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.runtime.saveable.rememberSaveableStateHolder
import androidx.compose.ui.Modifier
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import io.github.tgd1975.kolophon.gestaltung.Sammlungsband

private fun titel(seite: Seite) = when (seite) {
    Seite.Aufnehmen -> "Aufnehmen"
    Seite.Posteingang -> "Posteingang"
    Seite.Verkauf -> "Verkauf"
    Seite.Einrichtung -> "Einrichtung"
    Seite.Warteschlange -> "Warteschlange"
    Seite.StandortScan -> "Standort"
    Seite.Regalfoto -> "Regalfoto"
    Seite.Kasten -> "Ganzer Kasten"
    is Seite.Einzelbuch -> if (seite.exemplar == null) "Einzelnes Buch" else "Nachscan"
    is Seite.Markieren -> "Vormerken"
    is Seite.Buch -> "Buch"
    is Seite.Boden -> "Freigeben"
    is Seite.Isbn -> "ISBN scannen"
}

/** Jede Seite hat oben die Sammlung; die Hauptseiten haben unten die Leiste. */
@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun Rahmen(modell: AppModell) {
    val stand by modell.stand.collectAsStateWithLifecycle()
    val lauf by modell.letzterLauf.collectAsStateWithLifecycle()
    val seite = modell.seite
    val sammlung = modell.verbindung.sammlung
    val verkauf = sammlung?.zumAufloesen == true && stand.info?.faehigkeiten?.contains("verkauf") != false
    val gespeichert = rememberSaveableStateHolder()
    // Was eine Seite sich gemerkt hat, gilt nur, solange sie offen ist: kein Barcode vom letzten Buch.
    val offeneSeiten = modell.seiten.map { it.toString() }
    var vorherige by remember { mutableStateOf(offeneSeiten) }
    LaunchedEffect(offeneSeiten) {
        (vorherige - offeneSeiten.toSet()).forEach(gespeichert::removeState)
        vorherige = offeneSeiten
    }

    BackHandler(enabled = seite != Seite.Aufnehmen && modell.seiten.size > 1) { modell.zurueck() }
    // Wer den Posteingang verlässt, hat das Neue gesehen.
    LaunchedEffect(seite == Seite.Posteingang, stand.neu) {
        if (seite == Seite.Posteingang && stand.neu > 0) modell.allesGesehen()
    }
    LaunchedEffect(seite) { modell.meldung = null }

    Scaffold(
        topBar = {
            Column {
                Sammlungsband(sammlung?.name ?: "Noch keine Sammlung")
                TopAppBar(
                    title = { Text(titel(seite), maxLines = 1, overflow = TextOverflow.Ellipsis) },
                    windowInsets = WindowInsets(0, 0, 0, 0),
                    navigationIcon = {
                        if (seite !is Seite.Wurzel && modell.seiten.size > 1) {
                            IconButton(modell::zurueck) {
                                Icon(Icons.AutoMirrored.Filled.ArrowBack, "Zurück")
                            }
                        }
                    },
                    actions = {
                        if (seite is Seite.Wurzel) {
                            IconButton({ modell.oeffne(Seite.Warteschlange) }) {
                                Icon(Icons.AutoMirrored.Filled.List, "Warteschlange")
                            }
                            IconButton({ modell.oeffne(Seite.Einrichtung) }) {
                                Icon(Icons.Filled.Settings, "Einrichtung")
                            }
                        }
                    },
                )
            }
        },
        bottomBar = {
            if (seite is Seite.Wurzel && sammlung != null) {
                NavigationBar {
                    NavigationBarItem(
                        seite == Seite.Aufnehmen, { modell.oeffne(Seite.Aufnehmen) },
                        { Icon(Icons.Filled.Add, null) }, label = { Text("Aufnehmen", maxLines = 1) },
                    )
                    NavigationBarItem(
                        seite == Seite.Posteingang, { modell.oeffne(Seite.Posteingang) },
                        {
                            BadgedBox({ if (stand.neu > 0) Badge { Text("${stand.neu}") } }) {
                                Icon(Icons.Filled.MailOutline, null)
                            }
                        },
                        label = { Text("Posteingang", maxLines = 1) },
                    )
                    if (verkauf) {
                        NavigationBarItem(
                            seite == Seite.Verkauf, { modell.oeffne(Seite.Verkauf) },
                            { Icon(Icons.Filled.ShoppingCart, null) }, label = { Text("Verkauf", maxLines = 1) },
                        )
                    }
                }
            }
        },
    ) { rand ->
        Column(Modifier.fillMaxSize().padding(rand).consumeWindowInsets(rand).imePadding()) {
            modell.verpasst?.let {
                Box(Modifier.padding(horizontal = 16.dp, vertical = 8.dp)) { Warnung(it) }
            }
            Box(Modifier.weight(1f).fillMaxWidth()) {
                gespeichert.SaveableStateProvider(seite.toString()) {
                    when (seite) {
                        Seite.Aufnehmen -> Aufnehmen(modell, stand, lauf)
                        Seite.Posteingang -> Posteingang(modell, stand)
                        Seite.Verkauf -> Verkauf(modell, stand)
                        Seite.Einrichtung -> Einrichtung(modell, stand)
                        Seite.Warteschlange -> Warteschlange(modell, stand, lauf)
                        Seite.StandortScan -> StandortScan(modell)
                        Seite.Regalfoto -> Regalfoto(modell, stand)
                        Seite.Kasten -> Kasten(modell, stand)
                        is Seite.Einzelbuch -> Einzelbuch(modell, stand, seite.exemplar)
                        is Seite.Markieren -> Markieren(modell, stand, seite.bild)
                        is Seite.Buch -> BuchSeite(modell, stand, seite.exemplar)
                        is Seite.Boden -> BodenSeite(modell, stand, seite)
                        is Seite.Isbn -> IsbnScan(modell, stand, seite.exemplar)
                    }
                }
            }
        }
    }
}
