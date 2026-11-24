#!/usr/bin/env python3
"""Integrate CR v0.4 without modifying/losing the upstream uploaded v0.2 ZIP."""
from pathlib import Path
import shutil
import sys
root=Path(sys.argv[1]).resolve()
code=root/"app/src/main/java/dev/comictranslate/cr"
base=Path(__file__).resolve().parent/"v04"
for name in (
    "ComicReaderActivity.kt","ZoomableComicView.kt",
    "BubbleTextRenderer.kt","OpusOnnxBackend.kt"
):
    shutil.copy2(base/name,code/name)

old=code/"MlKitLocalBackend.kt"
if old.exists():old.unlink()

gradle=root/"app/build.gradle.kts"
text=gradle.read_text("utf8")
old_dependency='implementation("com.google.mlkit:translate:17.0.3")'
if text.count(old_dependency)!=1:raise RuntimeError("Unexpected ML Kit translation dependency")
text=text.replace(old_dependency,
    'implementation("com.microsoft.onnxruntime:onnxruntime-android:1.24.3")')
text=text.replace('versionCode = 2','versionCode = 4')
text=text.replace('versionName = "0.2.0-UI-preview"','versionName = "0.4.0-OPUS-zoom"')
gradle.write_text(text,"utf8")

main=code/"MainActivity.kt"
source=main.read_text("utf8")
if source.count("MlKitLocalBackend()")!=1:
    raise RuntimeError("Expected old translation backend in MainActivity")
source=source.replace("MlKitLocalBackend()","OpusOnnxBackend(applicationContext)")
main.write_text(source,"utf8")

home=code/"HomeActivity.kt"
source=home.read_text("utf8")
source=source.replace("ML Kit على الجهاز بعد تنزيل النموذج · PaddleOCR اختياري",
    "OPUS-MT محلي مستقل للترجمة · ML Kit لا يزال للـOCR فقط")
source=source.replace("الترجمة التجريبية تحتاج تنزيل نموذج ML Kit مرة واحدة.",
    "يُحمّل OPUS-MT نموذج الإنجليزية والعربية مرة واحدة. OCR ما زال يعتمد على ML Kit.")
# Keep translation as a reader action rather than a separate main navigation tab.
source=source.replace('Triple("文","الترجمة",null)',
    'Triple("▶","استئناف",null)')
source=source.replace('if(target==null) startActivity(Intent(this@HomeActivity,MainActivity::class.java)) else',
    'if(target==null) openRecent() else')
home.write_text(source,"utf8")
print("CR v0.4 integrated: OPUS MT ONNX translation, book progress, pinch zoom, bubble-only output")
