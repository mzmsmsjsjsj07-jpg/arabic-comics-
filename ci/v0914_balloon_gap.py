from pathlib import Path
import sys,re,shutil
root=Path(sys.argv[1])
app=root/"app/src/main/java/dev/comictranslate/cr"
p=app/"BalloonMaskDetector.kt"
s=p.read_text()
old="        val queue=IntArray(w*h)"
assert s.count(old)==1
s=s.replace(old,"        val repaired=SmallBalloonGap.seal(mask,w,h)\n        repaired.copyInto(mask)\n"+old)
p.write_text(s)
shutil.copyfile("ci/SmallBalloonGap.kt",app/"SmallBalloonGap.kt")
t=root/"app/src/test/java/dev/comictranslate/cr/SmallBalloonGapTest.kt"
t.parent.mkdir(parents=True,exist_ok=True)
shutil.copyfile("ci/SmallBalloonGapTest.kt",t)
for name in ("ComicTranslateService.kt","ComicReaderActivity.kt"):
    p=app/name
    p.write_text(p.read_text().replace("v0913","v0914"))
p=root/"app/build.gradle.kts"
s=p.read_text()
s,n=re.subn(r'(\bversionCode\s*=\s*)\d+',r'\g<1>21',s);assert n==1
s,n=re.subn(r'\bversionName\s*=\s*"[^"]+"','versionName = "0.9.14"',s);assert n==1
p.write_text(s)
