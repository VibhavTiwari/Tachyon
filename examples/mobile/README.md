# Phone integration checks

These two test apps run a native Tachyon calculation, trigger checked integer overflow and run the calculation again. A successful run displays **0, 1, 0**. The first and last calls check that the factorial of 5 is 120. A wrong calculation returns 2. The middle call must report an error and return 1 without taking the app down.

The developer builds require the platform SDKs and your own signing setup. No keys, profiles, compiled objects or signed apps belong in this directory.

## Prepare both apps

Run the following from the repository root on Apple Silicon macOS or x86-64 Linux.

```sh
./bin/tachyon mobile check
mkdir -p build
./bin/tachyon mobile prepare --production build/phone-production
./bin/tachyon mobile prepare --dev build/phone-dev
```

Choose fresh output directories. The first command runs host controls, checks the Android ELF headers, validates the renamed iOS entry points against the compiler output and compares two independent builds per mode. It never installs or launches a phone app.

## Android ARM64

Use a JDK with `javac` and `jar`, the Android SDK platform for API 35, Build Tools 35.0.0 and `adb`. Set `ANDROID_HOME` to the absolute SDK path. Set `ANDROID_TOOLS` to select a different compatible Build Tools directory. Use a separate **test** keystore with one key. The SDK prompts for its password.

```sh
./bin/tachyon mobile build-android build/phone-production/android /absolute/path/to/test.jks
cd build/phone-production/android
adb -s "$ANDROID_SERIAL" install -r Probe.apk
adb -s "$ANDROID_SERIAL" shell am start -S -n org.example.tachyonprobe/.Probe
```

The APK contains two executable files in its ARM64 native directory. The Android installer extracts them from the signed package. The activity starts each as a child process with a ten-second timeout and checks the overflow diagnostic. The `.so` filenames allow installer extraction. They are standalone executables and cannot be loaded as JNI libraries. A device that blocks execution or extraction fails the check. The app never downloads code or runs files from a writable data directory.

## iPhone

Open the prepared project on a Mac with Xcode. The target uses the device SDK and requires iOS 15 or newer. Select a development team for the Probe target, choose a unique bundle identifier, select a paired iPhone and run. Alternatively, with a matching local development profile and the three environment variables below set, use the following from the repository root.

```sh
cd build/phone-production/ios
xcodebuild -project Probe.xcodeproj -target Probe -configuration Debug \
    -sdk iphoneos DEVELOPMENT_TEAM="$TEAM_ID" PRODUCT_BUNDLE_IDENTIFIER="$BUNDLE_ID" \
    CONFIGURATION_BUILD_DIR="$PWD/product" build
codesign --verify --strict product/Probe.app
xcrun devicectl device install app --device "$DEVICE_ID" product/Probe.app
xcrun devicectl device process launch --device "$DEVICE_ID" "$BUNDLE_ID"
```

The test host supplies the app's main entry point. The [Tachyon preparation tool](../../tools/platform/src/phone.ty) checks each Mach-O symbol table and changes only the five-byte name `_main` to `_pass` or `_fail`. Xcode links the two objects into a SwiftUI app. Each probe takes no arguments, returns its status in the ARM64 result register and writes any diagnostic to standard error. The private Swift declarations are specific to this probe and its calling convention. Keep the app in the foreground and check the Xcode console for the overflow message.

## Collect device evidence

Repeat both installations using `build/phone-dev`. For each run, record the source revision, compiler mode, SDK and OS versions, device model, signature verification result, displayed codes and diagnostic. Confirm a second launch works. Do not record signing secrets, profiles or device serial numbers. Cross-build or emulation results alone leave device validation open.
