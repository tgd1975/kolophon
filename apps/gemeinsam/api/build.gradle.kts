// Der Vertrag auf der Seite der App: Körper, Ereignisse, Zugriff auf die API. Ohne Android.
plugins {
    `java-library`
    `java-test-fixtures`
    alias(libs.plugins.kotlin.jvm)
    alias(libs.plugins.kotlin.serialization)
}

java {
    sourceCompatibility = JavaVersion.VERSION_17
    targetCompatibility = JavaVersion.VERSION_17
}

kotlin {
    compilerOptions { jvmTarget.set(org.jetbrains.kotlin.gradle.dsl.JvmTarget.JVM_17) }
}

dependencies {
    api(libs.serialization.json)
    testFixturesImplementation(libs.schema.validator)
    testImplementation(libs.junit)
    testImplementation(libs.mockwebserver)
}
