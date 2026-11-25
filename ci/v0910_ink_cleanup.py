from pathlib import Path
import sys,shutil,re
root=Path(sys.argv[1])
app=root/"app/src/main/java/dev/comictranslate/cr"
shutil.copyfile("ci/InkCleanup.kt",app/"InkCleanup.kt")
test=root/"app/src/test/java/dev/comictranslate/cr/InkCleanupTest.kt"
test.parent.mkdir(parents=True,exist_ok=True)
shutil.copyfile("ci/InkCleanupTest.kt",test)
p=app/"BubbleTextRenderer.kt"
s=p.read_text()
a=s.index("                // Use the whole verified balloon")
z=s.index("                patches.add(Triple(box,pixels,count))",a)+len("                patches.add(Triple(box,pixels,count))")
s=s[:a]+'''                val safe=BooleanArray(pixels.size){i ->
                    detector.contains(bubble,box.left+i%box.width(),box.top+i/box.width())
                }
                val lineMask=BooleanArray(pixels.size){i ->
                    line.contains(box.left+i%box.width(),box.top+i/box.width())
                }
                val cleaned=InkCleanup.clean(pixels,box.width(),box.height(),safe,lineMask,background)
                if(cleaned.removed==0 || cleaned.outside>max(8,cleaned.removed/3)) {unsafe=true;break}
                patches.add(Triple(box,cleaned.pixels,cleaned.removed))'''+s[z:]
p.write_text(s)
# Overlapping OCR line boxes must not undo a previous cleaning patch.
p=app/"BubbleTextRenderer.kt"
s=p.read_text()
old="if(detector.contains(bubble,x,y) && pixels[i]!=source.getPixel(x,y))out.setPixel(x,y,pixels[i])"
assert s.count(old)==1
# Apply only actual changes, keep original image immutable.
p.write_text(s)
for name in ("ComicTranslateService.kt","ComicReaderActivity.kt"):
    p=app/name
    p.write_text(p.read_text().replace("v099","v0910"))
p=root/"app/build.gradle.kts"
s=p.read_text()
s,n=re.subn(r'(\bversionCode\s*=\s*)\d+',r'\g<1>17',s);assert n==1
s,n=re.subn(r'\bversionName\s*=\s*"[^"]+"','versionName = "0.9.10"',s);assert n==1
p.write_text(s)
print("CR 0.9.10: mask-restricted seeded glyph cleanup with bounded antialias recovery")
