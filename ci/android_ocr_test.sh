#!/usr/bin/env bash
set -euo pipefail
sdk="${ANDROID_HOME:-/usr/local/lib/android/sdk}"
export ANDROID_HOME="$sdk" ANDROID_SDK_ROOT="$sdk"
export PATH="$sdk/platform-tools:$sdk/emulator:$PATH"
sdkmanager="$(find "$sdk/cmdline-tools" -type f -name sdkmanager | sort -V | tail -1)"
avdmanager="$(dirname "$sdkmanager")/avdmanager"
test -e /dev/kvm || { echo "::error::KVM unavailable; Android instrumentation not verified"; exit 1; }
sudo chmod a+rw /dev/kvm
"$sdkmanager" --sdk_root="$sdk" 'emulator' 'platform-tools' 'system-images;android-35;google_apis;x86_64'
echo no | "$avdmanager" create avd --force -n cr-api35 -k 'system-images;android-35;google_apis;x86_64'
mkdir -p "$GITHUB_WORKSPACE/audit"
emulator -avd cr-api35 -no-window -no-audio -no-boot-anim -no-snapshot -gpu swiftshader_indirect -memory 4096 -cores 4 > "$GITHUB_WORKSPACE/audit/emulator.log" 2>&1 &
pid=$!
cleanup() {
    adb logcat -d -s CR-DEVICE-TEST AndroidRuntime > "$GITHUB_WORKSPACE/audit/device-log.txt" 2>&1 || true
    adb emu kill || kill "$pid" || true
}
trap cleanup EXIT
timeout 300 adb wait-for-device
timeout 300 bash -c 'until [[ "$(adb shell getprop sys.boot_completed | tr -d "\r")" == "1" ]]; do sleep 3; done'
adb shell input keyevent 82
adb shell svc wifi disable
adb shell svc data disable
cd "$GITHUB_WORKSPACE/workspace/ComicBotCrAndroid"
gradle --no-daemon -PcrEmulatorTest=true :app:connectedDebugAndroidTest
