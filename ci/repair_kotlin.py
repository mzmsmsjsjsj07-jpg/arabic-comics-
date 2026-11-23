#!/usr/bin/env python3
"""Apply focused Kotlin source fixes to the archived CR 0.2.0 project.

The original ZIP remains unchanged. This compatibility patch is intentionally
strict: unexpected input fails rather than silently masking a different issue.
"""
from pathlib import Path
import sys

root = Path(sys.argv[1]).resolve() / "app/src/main/java/dev/comictranslate/cr"

def replace_one(filename, before, after, count=1):
    p = root / filename
    source = p.read_text(encoding="utf-8")
    n = source.count(before)
    if n != count:
        raise SystemExit(f"Unexpected {filename}: expected {count} matches, got {n}: {before!r}")
    p.write_text(source.replace(before, after), encoding="utf-8")

for filename in ("HomeActivity.kt", "ComicReaderActivity.kt", "MainActivity.kt"):
    replace_one(filename, "fillViewport", "isFillViewport")

replace_one(
    "HomeActivity.kt",
    "val bar = CrUi.horizontal(this).apply { setPadding(0,CrUi.dp(this,12),0,CrUi.dp(this,14)) }",
    "val bar = CrUi.horizontal(this).apply { setPadding(0,CrUi.dp(this@HomeActivity,12),0,CrUi.dp(this@HomeActivity,14)) }",
)
replace_one(
    "HomeActivity.kt",
    "val title = CrUi.vertical(this).apply { setPadding(CrUi.dp(this,12),0,CrUi.dp(this,12),0) }",
    "val title = CrUi.vertical(this).apply { setPadding(CrUi.dp(this@HomeActivity,12),0,CrUi.dp(this@HomeActivity,12),0) }",
)
replace_one(
    "ComicReaderActivity.kt",
    "intArrayOf(0xFF046EA6,0xFF093D83)",
    "intArrayOf(0xFF046EA6.toInt(),0xFF093D83.toInt())",
)
print("Applied Kotlin compilation fixes to CR 0.2.0 sources.")

# Prefer Google's official Maven Central mirror to avoid intermittent HTTP 429
# on GitHub runners; retain Maven Central as a fallback.
project = Path(sys.argv[1]).resolve()
settings = project / "settings.gradle.kts"
source = settings.read_text(encoding="utf-8")
before = "repositories { google(); mavenCentral() }"
after = ('repositories { google(); '
         'maven { url = uri("https://maven-central.storage-download.googleapis.com/maven2/") }; '
         'mavenCentral() }')
if source.count(before) != 2:
    raise SystemExit("Unexpected Gradle repository declarations")
settings.write_text(source.replace(before, after), encoding="utf-8")
print("Configured Google Maven Central mirror before Maven Central.")
