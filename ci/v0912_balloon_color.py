from pathlib import Path
import sys,re
root=Path(sys.argv[1])
app=root/"app/src/main/java/dev/comictranslate/cr"
p=app/"BalloonMaskDetector.kt"
s=p.read_text()
def edit(old,new):
    global s
    assert s.count(old)==1,(old[:100],s.count(old))
    s=s.replace(old,new)
edit("if(brightness>=166 && chroma<=85)mask[i]=1","if(brightness>=145 && (chroma<=85 || brightness>=155))mask[i]=1")
# Prevent connected components from crossing sharp color boundaries.
for direction in ("x>0","x<w-1","y>0","y<h-1"):
    pass
old="if(mask[n].toInt()!=0 && labels[n]==0) {labels[n]=id;queue[write++]=n}"
assert s.count(old)==4
s=s.replace(old,"if(mask[n].toInt()!=0 && labels[n]==0 && BalloonColorPolicy.compatible(colorPixels[seed],colorPixels[n])) {labels[n]=id;queue[write++]=n}")
edit("val inside=mask(bubble)","val inside=mask(bubble)\n        val reference=background(bubble) ?: return 0f\n        val referenceLum=BalloonColorPolicy.luma(reference)")
edit("if((r*30+g*59+bb*11)/100<128 && maxOf(r,g,bb)-minOf(r,g,bb)<70)","if(referenceLum-(r*30+g*59+bb*11)/100>=40)")
# Require uniform fill before matching, not just at rendering time.
edit("if(fraction<.72f)return@mapNotNull null","if(fraction<.72f)return@mapNotNull null\n            if(background(b)==null)return@mapNotNull null")
# Cache color estimates since OCR may match many lines.
edit("    fun background(bubble:Bubble):Int? {","    private val backgroundCache=HashMap<Int,Int?>()\n    fun background(bubble:Bubble):Int? {\n        if(backgroundCache.containsKey(bubble.id))return backgroundCache[bubble.id]\n        return estimateBackground(bubble).also {backgroundCache[bubble.id]=it}\n    }\n    private fun estimateBackground(bubble:Bubble):Int? {")
p.write_text(s)
for name in ("ComicTranslateService.kt","ComicReaderActivity.kt"):
    p=app/name
    p.write_text(p.read_text().replace("v0911","v0912"))
p=root/"app/build.gradle.kts"
s=p.read_text()
s,n=re.subn(r'(\bversionCode\s*=\s*)\d+',r'\g<1>19',s);assert n==1
s,n=re.subn(r'\bversionName\s*=\s*"[^"]+"','versionName = "0.9.12"',s);assert n==1
p.write_text(s)
import shutil
shutil.copyfile("ci/BalloonColorPolicy.kt",app/"BalloonColorPolicy.kt")
t=root/"app/src/test/java/dev/comictranslate/cr/BalloonColorPolicyTest.kt"
t.parent.mkdir(parents=True,exist_ok=True)
shutil.copyfile("ci/BalloonColorPolicyTest.kt",t)
