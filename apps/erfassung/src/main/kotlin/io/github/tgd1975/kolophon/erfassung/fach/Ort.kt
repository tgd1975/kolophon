package io.github.tgd1975.kolophon.erfassung.fach

import io.github.tgd1975.kolophon.api.Standort

/** Ein ganzer Kasten geht über alle Böden; alles andere gehört genau an seinen Platz. */
fun gleicherOrt(art: String, a: Standort, b: Standort): Boolean = if (art == "kasten") a.kasten == b.kasten else a == b
