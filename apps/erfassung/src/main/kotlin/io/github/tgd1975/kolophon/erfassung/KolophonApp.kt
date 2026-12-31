package io.github.tgd1975.kolophon.erfassung

import android.app.Application

class KolophonApp : Application() {
    val behaelter by lazy { Behaelter(this) }
}
