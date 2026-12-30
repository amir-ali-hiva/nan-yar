plugins {
    id("com.android.application")
    // The Flutter Gradle Plugin must be applied after the Android and Kotlin Gradle plugins.
    id("dev.flutter.flutter-gradle-plugin")
}

android {
    namespace = "ir.nanyar.nanyar"
    compileSdk = flutter.compileSdkVersion
    ndkVersion = flutter.ndkVersion

    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }

    val keystore = providers.environmentVariable("NANYAR_KEYSTORE").orNull
    if (!keystore.isNullOrBlank()) {
        val signing = signingConfigs.create("distribution") {
            storeFile = file(keystore)
            storePassword = providers.environmentVariable("NANYAR_STORE_PASSWORD").get()
            keyAlias = providers.environmentVariable("NANYAR_KEY_ALIAS").get()
            keyPassword = providers.environmentVariable("NANYAR_KEY_PASSWORD").get()
        }
        buildTypes.getByName("release") {
            signingConfig = signing
        }
    }

    defaultConfig {
        applicationId = "ir.nanyar.nanyar"
        // You can update the following values to match your application needs.
        // For more information, see: https://flutter.dev/to/review-gradle-config.
        minSdk = flutter.minSdkVersion
        targetSdk = flutter.targetSdkVersion
        // Uses the version code from pubspec.yaml. When using split APKs, 1000 * ABI_VERSION
        // is added automatically by Flutter. (https://developer.android.com/studio/build/configure-apk-splits#configure-APK-versions)
        // You can force using the value of versionCode by specifying the `-P force-version-code-ignoring-abi=true`
        // flag during build.
        versionCode = flutter.versionCode
        versionName = flutter.versionName
    }

}

kotlin {
    compilerOptions {
        jvmTarget = org.jetbrains.kotlin.gradle.dsl.JvmTarget.JVM_17
    }
}

flutter {
    source = "../.."
}
