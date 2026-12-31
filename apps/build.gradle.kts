plugins {
    alias(libs.plugins.android.application) apply false
    alias(libs.plugins.android.library) apply false
    alias(libs.plugins.kotlin.android) apply false
    alias(libs.plugins.kotlin.jvm) apply false
    alias(libs.plugins.kotlin.compose) apply false
    alias(libs.plugins.kotlin.serialization) apply false
    alias(libs.plugins.ksp) apply false
}

// Speicher begrenzen: Tests laufen nacheinander in einer eigenen, kleinen JVM.
subprojects {
    tasks.withType<Test>().configureEach {
        maxParallelForks = 1
        maxHeapSize = "1g"
        // Der Vertrag ist die einzige Stelle, die die Apps außerhalb von apps/ lesen (nur in Tests).
        val vertrag = rootProject.layout.projectDirectory.dir("../contracts")
        inputs.dir(vertrag.dir("beispiele"))
        inputs.files(fileTree(vertrag) { include("*.json", "api/*.json", "ereignisse/*.json") })
        systemProperty("kolophon.vertrag", vertrag.asFile.canonicalPath)
    }
}
