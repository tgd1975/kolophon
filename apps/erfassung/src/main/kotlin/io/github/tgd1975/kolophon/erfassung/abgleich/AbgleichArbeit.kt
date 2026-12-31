package io.github.tgd1975.kolophon.erfassung.abgleich

import android.content.Context
import androidx.work.BackoffPolicy
import androidx.work.Constraints
import androidx.work.CoroutineWorker
import androidx.work.ExistingPeriodicWorkPolicy
import androidx.work.ExistingWorkPolicy
import androidx.work.ListenableWorker
import androidx.work.NetworkType
import androidx.work.OneTimeWorkRequestBuilder
import androidx.work.PeriodicWorkRequestBuilder
import androidx.work.WorkManager
import androidx.work.WorkerParameters
import io.github.tgd1975.kolophon.api.Serveradresse
import io.github.tgd1975.kolophon.erfassung.KolophonApp
import java.util.concurrent.TimeUnit

/** Der Abgleich im Hintergrund: übersteht das Schließen der App und den Neustart des Handys. */
object AbgleichArbeit {
    private const val EINMAL = "abgleich"
    private const val REGELMAESSIG = "abgleich-regelmaessig"

    /** Über USB braucht es kein Netz, sonst würde die Arbeit im Flugmodus nie beginnen. */
    fun bedingungen(adresse: Serveradresse): Constraints = Constraints.Builder()
        .setRequiredNetworkType(if (adresse.ueberUsb) NetworkType.NOT_REQUIRED else NetworkType.CONNECTED)
        .build()

    fun ergebnis(lauf: Ergebnis): ListenableWorker.Result =
        if (lauf == Ergebnis.SPAETER) ListenableWorker.Result.retry() else ListenableWorker.Result.success()

    fun plane(context: Context, adresse: Serveradresse) {
        val arbeit = OneTimeWorkRequestBuilder<Arbeiter>()
            .setConstraints(bedingungen(adresse))
            .setBackoffCriteria(BackoffPolicy.EXPONENTIAL, 30, TimeUnit.SECONDS)
            .build()
        val regelmaessig = PeriodicWorkRequestBuilder<Arbeiter>(15, TimeUnit.MINUTES)
            .setConstraints(bedingungen(adresse))
            .build()
        WorkManager.getInstance(context).run {
            enqueueUniqueWork(EINMAL, ExistingWorkPolicy.APPEND_OR_REPLACE, arbeit)
            enqueueUniquePeriodicWork(REGELMAESSIG, ExistingPeriodicWorkPolicy.UPDATE, regelmaessig)
        }
    }

    class Arbeiter(context: Context, parameter: WorkerParameters) : CoroutineWorker(context, parameter) {
        override suspend fun doWork(): Result {
            val behaelter = (applicationContext as KolophonApp).behaelter
            behaelter.verarbeiteRohbilder()
            val lauf = behaelter.gleicheAb()
            return if (lauf == null) Result.success() else ergebnis(lauf.ergebnis)
        }
    }
}
