from pathlib import Path
import sys,shutil,re
root=Path(sys.argv[1])
app=root/"app/src/main/java/dev/comictranslate/cr"
p=app/"BalloonMaskDetector.kt"
s=p.read_text()
s=s.replace("        val mask=ByteArray(w*h)","        val neural=NeuralBalloonEngine.active.get()?.mask(source,w,h)\n        val mask=neural ?: ByteArray(w*h)")
s=s.replace("        for(i in colorPixels.indices) {","        if(neural==null)for(i in colorPixels.indices) {",1)
s=s.replace("        val repaired=SmallBalloonGap.seal(mask,w,h)\n        repaired.copyInto(mask)","        if(neural==null)SmallBalloonGap.seal(mask,w,h).copyInto(mask)")
s=s.replace("BalloonColorPolicy.compatible(colorPixels[seed],colorPixels[n])","(neural!=null || BalloonColorPolicy.compatible(colorPixels[seed],colorPixels[n]))")
assert s.count("neural!=null ||")==4
p.write_text(s)
shutil.copyfile("ci/NeuralBalloonEngine.kt",app/"NeuralBalloonEngine.kt")
p=app/"ComicTranslateService.kt"
s=p.read_text()
a="        var pageDetail=\"\"\n        try {"
assert s.count(a)==1
s=s.replace(a,a+"\n            NeuralBalloonEngine.active.set(NeuralBalloonEngine(applicationContext))")
a="            try {if(::analyzer.isInitialized)analyzer.close()}catch(_:Exception){}"
assert s.count(a)==1
s=s.replace(a,"            try {NeuralBalloonEngine.active.get()?.close()}catch(_:Exception){} finally {NeuralBalloonEngine.active.remove()}\n"+a)
p.write_text(s)
for name in ("ComicTranslateService.kt","ComicReaderActivity.kt"):
    p=app/name
    p.write_text(p.read_text().replace("v0922","v0923"))
p=root/"app/build.gradle.kts"
s=p.read_text()
s,n=re.subn(r'(\bversionCode\s*=\s*)\d+',r'\g<1>30',s);assert n==1
s,n=re.subn(r'\bversionName\s*=\s*"[^"]+"','versionName = "0.9.23"',s);assert n==1
p.write_text(s)
