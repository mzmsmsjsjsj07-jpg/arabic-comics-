#!/usr/bin/env python3
"""CR 0.6 runtime fixes: tolerant per-bubble inference, pastel balloon policy,
retries for falsely completed pages and improved error reports.
Apply AFTER ci/v05_apply.py.
"""
from pathlib import Path
import shutil
import sys
root=Path(sys.argv[1]).resolve()
app=root/"app/src/main"
code=app/"java/dev/comictranslate/cr"
assets=Path(__file__).resolve().parent/"v06"
for name in ("ResilientPageTranslator.kt","BubbleColorPolicy.kt"):
    shutil.copy2(assets/name,code/name)

gradle=root/"app/build.gradle.kts"
text=gradle.read_text("utf8")
assert "versionCode = 5" in text
text=text.replace("versionCode = 5","versionCode = 6")
text=text.replace('versionName = "0.5.0-background-translation"',
                  'versionName = "0.6.0-translation-recovery"')
gradle.write_text(text,"utf8")

target=root/"app/src/test/java/dev/comictranslate/cr"
target.mkdir(parents=True,exist_ok=True)
shutil.copy2(assets/"BubbleColorPolicyTest.kt",target/"BubbleColorPolicyTest.kt")

print("CR v0.6 installed: resilient OCR phrase translation, pastel bubbles and tests")
