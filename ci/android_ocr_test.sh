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
    timeout -k 2s 10s adb logcat -d -s CR-DEVICE-TEST AndroidRuntime > "$GITHUB_WORKSPACE/audit/device-log.txt" 2>&1 || true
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
echo "Running Android instrumentation"
timeout -k 15s 15m gradle --no-daemon -PcrEmulatorTest=true :app:connectedDebugAndroidTest
