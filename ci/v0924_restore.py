from pathlib import Path
import sys,re
root=Path(sys.argv[1])
app=root/"app/src/main/java/dev/comictranslate/cr"
p=app/"ComicTranslateService.kt"
s=p.read_text()
a="            NeuralBalloonEngine.active.set(NeuralBalloonEngine(applicationContext))"
assert s.count(a)==1
# Keep neural mode opt-in until real page rendering has been verified.
s=s.replace(a,"""            if (getSharedPreferences("cr_experimental", MODE_PRIVATE).getBoolean("neural_balloon", false)) {
                try {
                    NeuralBalloonEngine.active.set(NeuralBalloonEngine(applicationContext))
                } catch (e: Exception) {
                    android.util.Log.w("CRBalloon", "Neural initialization failed; using legacy detector", e)
                }
            }""")
p.write_text(s)
p=app/"BalloonMaskDetector.kt"
s=p.read_text()
a="        val neural=NeuralBalloonEngine.active.get()?.mask(source,w,h)"
assert s.count(a)==1
s=s.replace(a,"""        val neural=try {
            NeuralBalloonEngine.active.get()?.mask(source,w,h)?.takeIf { m ->
                val count=m.count { it.toInt()!=0 }
                count>=32 && count<m.size/2
            }
        } catch (e: Exception) {
            android.util.Log.w("CRBalloon", "Neural inference failed; using legacy detector", e)
            null
        }""")
p.write_text(s)
for name in ("ComicTranslateService.kt","ComicReaderActivity.kt"):
    p=app/name
    p.write_text(p.read_text().replace("v0923","v0924"))
p=root/"app/build.gradle.kts"
s=p.read_text()
s,n=re.subn(r'(\bversionCode\s*=\s*)\d+',r'\g<1>31',s);assert n==1
s,n=re.subn(r'\bversionName\s*=\s*"[^"]+"','versionName = "0.9.24"',s);assert n==1
p.write_text(s)
