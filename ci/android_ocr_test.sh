#!/usr/bin/env bash
set -euo pipefail
sdk="${ANDROID_HOME:-/usr/local/lib/android/sdk}"
export ANDROID_HOME="$sdk" ANDROID_SDK_ROOT="$sdk"
export PATH="$sdk/platform-tools:$sdk/emulator:$PATH"
sdkmanager="$(find "$sdk/cmdline-tools" -type f -name sdkmanager | sort -V | tail -1)"
avdmanager="$(dirname "$sdkmanager")/avdmanager"
test -e /dev/kvm || { echo "::error::KVM unavailable; Android instrumentation not verified"; exit 1; }
sudo chmod a+rw /dev/kvm
# This is an ephemeral hosted runner. Keep the one NDK needed for JNI and
# discard completed build intermediates before the emulator allocates userdata.
ndk="$(find "$sdk/ndk" -mindepth 1 -maxdepth 1 -type d | sort -V | tail -1)"
test -f "$ndk/build/cmake/android.toolchain.cmake"
case "${RUNNER_ENVIRONMENT:-}" in
  github-hosted)
    for unused in "$sdk"/ndk/*; do
        if [ -d "$unused" ] && [ "$unused" != "$ndk" ]; then sudo rm -rf -- "$unused"; fi
    done
    rm -rf -- "$GITHUB_WORKSPACE/paddle-v6-sdk" \
        "$GITHUB_WORKSPACE/workspace/ComicBotCrAndroid/app/build" \
        "$GITHUB_WORKSPACE/workspace/ComicBotCrAndroid/comicbot/build"
    ;;
esac
df -h "$RUNNER_TEMP"
"$sdkmanager" --sdk_root="$sdk" 'emulator' 'platform-tools' 'system-images;android-35;google_apis;x86_64'
# Keep avdmanager and emulator on the same explicit per-job user directory.
export ANDROID_USER_HOME="$RUNNER_TEMP/cr-android-user"
export ANDROID_EMULATOR_HOME="$ANDROID_USER_HOME"
export ANDROID_AVD_HOME="$ANDROID_USER_HOME/avd"
mkdir -p "$ANDROID_AVD_HOME" "$HOME/.android"
avd_dir="$ANDROID_AVD_HOME/cr-api35.avd"
printf 'no\n' | "$avdmanager" create avd --force -n cr-api35 -p "$avd_dir" -k 'system-images;android-35;google_apis;x86_64'
test -s "$avd_dir/config.ini" || { echo "::error::AVD config.ini missing"; exit 1; }
sed -i '/^disk.dataPartition.size=/d' "$avd_dir/config.ini"
echo 'disk.dataPartition.size=1536M' >> "$avd_dir/config.ini"
# Ensure the emulator's name index exists even if avdmanager used another home.
printf 'avd.ini.encoding=UTF-8\npath=%s\npath.rel=avd/cr-api35.avd\ntarget=android-35\n' "$avd_dir" > "$ANDROID_AVD_HOME/cr-api35.ini"
"$sdk/emulator/emulator" -list-avds | tee "$RUNNER_TEMP/cr-avds.txt"
grep -Fxq cr-api35 "$RUNNER_TEMP/cr-avds.txt" || { echo "::error::AVD index not visible"; exit 1; }
"$sdk/emulator/emulator" -accel-check
export ANDROID_SERIAL=emulator-5554
mkdir -p "$GITHUB_WORKSPACE/audit"
"$sdk/emulator/emulator" -avd cr-api35 -port 5554 -no-window -no-audio -no-boot-anim -no-snapshot -gpu swiftshader -memory 3072 -cores 2 -partition-size 1536 > "$GITHUB_WORKSPACE/audit/emulator.log" 2>&1 &
pid=$!
cleanup() {
    timeout -k 2s 10s adb logcat -d -s CR-DEVICE-TEST AndroidRuntime > "$GITHUB_WORKSPACE/audit/device-log.txt" 2>&1 || true
    if [[ -s "$GITHUB_WORKSPACE/audit/device-log.txt" ]]; then tail -150 "$GITHUB_WORKSPACE/audit/device-log.txt"; fi
    timeout -k 2s 5s adb emu kill || true
    kill "$pid" 2>/dev/null || true
}
trap cleanup EXIT
echo "Waiting for emulator boot"
for attempt in $(seq 1 60); do
    if ! kill -0 "$pid" 2>/dev/null; then
        echo "::error::Emulator exited before boot"
        tail -80 "$GITHUB_WORKSPACE/audit/emulator.log"
        exit 1
    fi
    boot="$(timeout -k 1s 5s adb shell getprop sys.boot_completed 2>/dev/null | tr -d '\r' || true)"
    if [[ "$boot" == "1" ]]; then break; fi
    echo "Boot check $attempt/60"
    sleep 3
done
if [[ "$boot" != "1" ]]; then
    echo "::error::Emulator boot not confirmed"
    tail -80 "$GITHUB_WORKSPACE/audit/emulator.log"
    exit 1
fi
echo "Boot confirmed; configuring offline test"
timeout -k 2s 15s adb shell input keyevent 82
timeout -k 2s 15s adb shell svc wifi disable
timeout -k 2s 15s adb shell svc data disable
cd "$GITHUB_WORKSPACE/workspace/ComicBotCrAndroid"
echo "Building the emulator's x86_64 SentencePiece library"
git clone --quiet --depth 1 --branch v0.2.1 https://github.com/google/sentencepiece.git "$RUNNER_TEMP/cr-test-sentencepiece"
cmake -S comicbot/native-source -B "$RUNNER_TEMP/cr-test-spm" \
    -DCMAKE_TOOLCHAIN_FILE="$ndk/build/cmake/android.toolchain.cmake" \
    -DANDROID_ABI=x86_64 -DANDROID_PLATFORM=android-26 -DANDROID_STL=c++_static \
    -DCMAKE_BUILD_TYPE=Release -DCOMICBOT_SENTENCEPIECE_SOURCE="$RUNNER_TEMP/cr-test-sentencepiece"
cmake --build "$RUNNER_TEMP/cr-test-spm" --parallel 2
install -Dm644 "$RUNNER_TEMP/cr-test-spm/libcomicbot_sentencepiece.so" comicbot/src/main/jniLibs/x86_64/libcomicbot_sentencepiece.so
echo "Running Android instrumentation"
args=()
limit=20m
if [[ -n "${CR_CHAPTER_CBZ:-}" ]]; then
    test -f "$CR_CHAPTER_CBZ"
    adb push "$CR_CHAPTER_CBZ" /data/local/tmp/cr-issue11.cbz
    args+=("-Pandroid.testInstrumentationRunnerArguments.crChapter=true")
    limit=55m
else
    echo "Original chapter not staged; running synthetic fixtures only"
fi
timeout -k 15s "$limit" gradle --no-daemon -PcrEmulatorTest=true "${args[@]}" :app:connectedDebugAndroidTest
