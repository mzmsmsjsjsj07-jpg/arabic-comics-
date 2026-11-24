#!/usr/bin/env python3
"""Apply CR v0.5 after the validated 0.4 source is installed.
All runtime model files are packaged as APK assets by v05_model_assets.py.
"""
from pathlib import Path
import shutil
import sys

root=Path(sys.argv[1]).resolve()
source=Path(__file__).resolve().parent/"v05"
code=root/"app/src/main/java/dev/comictranslate/cr"
shutil.copy2(source/"ComicTranslateService.kt",code/"ComicTranslateService.kt")
shutil.copy2(source/"PackagedOpusBackend.kt",code/"PackagedOpusBackend.kt")
shutil.copy2(source/"BubbleTextRenderer.kt",code/"BubbleTextRenderer.kt")

reader=code/"ComicReaderActivity.kt"
s=reader.read_text("utf8")
if s.count("OpusOnnxBackend(applicationContext)")==0:
    raise RuntimeError("Expected OPUS backend in reader")
# The reader no longer opens the model; the service owns preparation and inference.
s=s.replace("OpusOnnxBackend(applicationContext)","PackagedOpusBackend(applicationContext)")
reader.write_text(s,"utf8")

main=code/"MainActivity.kt"
s=main.read_text("utf8")
if s.count("OpusOnnxBackend(applicationContext)")!=1:
    raise RuntimeError("Expected translation backend in separate screen")
main.write_text(s.replace("OpusOnnxBackend(applicationContext)",
    "PackagedOpusBackend(applicationContext)"),"utf8")

manifest=root/"app/src/main/AndroidManifest.xml"
s=manifest.read_text("utf8")
marker='    <uses-permission android:name="android.permission.INTERNET" />'
assert marker in s
s=s.replace(marker,marker+'''
    <uses-permission android:name="android.permission.POST_NOTIFICATIONS" />
    <uses-permission android:name="android.permission.FOREGROUND_SERVICE" />
    <uses-permission android:name="android.permission.FOREGROUND_SERVICE_DATA_SYNC" />
    <uses-permission android:name="android.permission.FOREGROUND_SERVICE_MEDIA_PROCESSING" />
''')
s=s.replace('        <activity android:name=".MainActivity"',
'''        <service android:name=".ComicTranslateService"
            android:exported="false"
            android:stopWithTask="false"
            android:foregroundServiceType="dataSync|mediaProcessing" />
        <activity android:name=".MainActivity"''')
manifest.write_text(s,"utf8")

gradle=root/"app/build.gradle.kts"
s=gradle.read_text("utf8")
s=s.replace("versionCode = 4","versionCode = 5")
s=s.replace('versionName = "0.4.0-OPUS-zoom"',
    'versionName = "0.5.0-background-translation"')
gradle.write_text(s,"utf8")

print("v0.5: foreground service, notification progress, packaged OFFLINE model and one-button reader wired")
