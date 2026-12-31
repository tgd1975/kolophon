// Die Erfassungs-App: Oberfläche, Warteschlange und Abgleich.
import groovy.json.JsonSlurper

plugins {
    alias(libs.plugins.android.application)
    alias(libs.plugins.kotlin.android)
    alias(libs.plugins.kotlin.compose)
    alias(libs.plugins.kotlin.serialization)
    alias(libs.plugins.ksp)
}

// Schwellen stehen in config/, nicht im Code.
val konfiguration = providers.fileContents(rootProject.layout.projectDirectory.file("../config/erfassung-app.json"))
    .asText.map { JsonSlurper().parseText(it) as Map<String, Any> }.get()

android {
    namespace = "io.github.tgd1975.kolophon.erfassung"
    compileSdk = libs.versions.compileSdk.get().toInt()

    defaultConfig {
        applicationId = "io.github.tgd1975.kolophon.erfassung"
        minSdk = libs.versions.minSdk.get().toInt()
        targetSdk = libs.versions.targetSdk.get().toInt()
        versionCode = 1
        versionName = "0.1.0"
        buildConfigField("double", "ZU_DUNKEL_UNTER", "${konfiguration.getValue("zu_dunkel_unter")}d")
        buildConfigField("double", "UNSCHARF_UNTER", "${konfiguration.getValue("unscharf_unter")}d")
        buildConfigField("int", "ABGLEICH_SEKUNDEN", "${konfiguration.getValue("abgleich_sekunden")}")
        for (name in listOf(
            "pruefsumme_versuche", "vorschlaege_hoechstens", "verkauf_minuten", "uhr_richtig_sekunden",
            "freigabe_je_ereignis", "abgewiesene_je_lauf", "rohbild_versuche", "eintrag_bytes_hoechstens",
            "eintrag_tiefe_hoechstens", "ausloesen_sekunden", "vorschau_kante", "foto_kante",
        )) {
            buildConfigField("int", name.uppercase(), "${konfiguration.getValue(name)}")
        }
    }
    androidResources { localeFilters += listOf("de") }
    buildFeatures {
        compose = true
        buildConfig = true
    }
    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }
    testOptions { unitTests.isIncludeAndroidResources = true }
    packaging { resources.excludes += "/META-INF/{AL2.0,LGPL2.1}" }
}

kotlin {
    compilerOptions { jvmTarget.set(org.jetbrains.kotlin.gradle.dsl.JvmTarget.JVM_17) }
}

ksp { arg("room.schemaLocation", "$projectDir/schemas") }

dependencies {
    implementation(project(":gemeinsam:api"))
    implementation(project(":gemeinsam:gestaltung"))
    implementation(project(":gemeinsam:kamera"))

    implementation(platform(libs.compose.bom))
    implementation(libs.compose.ui)
    implementation(libs.compose.material3)
    implementation(libs.compose.icons)
    implementation(libs.androidx.activity.compose)
    implementation(libs.androidx.core)
    implementation(libs.androidx.lifecycle.compose)
    implementation(libs.androidx.lifecycle.viewmodel)
    implementation(libs.coroutines.android)
    implementation(libs.room.runtime)
    implementation(libs.room.ktx)
    ksp(libs.room.compiler)
    implementation(libs.work.runtime)

    testImplementation(testFixtures(project(":gemeinsam:api")))
    testImplementation(libs.junit)
    testImplementation(libs.robolectric)
    testImplementation(libs.mockwebserver)
    testImplementation(libs.coroutines.test)
    testImplementation(libs.test.core)
    testImplementation(libs.work.testing)
    testImplementation(platform(libs.compose.bom))
    testImplementation(libs.compose.ui.test)
    // Die leere Activity, in der die Oberflächentests laufen; nur im Debug-Bau.
    debugImplementation(libs.compose.ui.test.manifest)
}
