from pathlib import Path
import sys,re,shutil
root=Path(sys.argv[1])
app=root/"app/src/main/java/dev/comictranslate/cr"
def edit(file,pairs):
    p=app/file
    s=p.read_text()
    for a,b in pairs:
        assert s.count(a)==1,(file,a,s.count(a))
        s=s.replace(a,b)
    p.write_text(s)
edit("BalloonMaskDetector.kt",[
("class BalloonMaskDetector(source: Bitmap)","class BalloonMaskDetector(source: Bitmap, useNeural:Boolean=true)"),
("private val colorPixels: IntArray","private val colorPixels: IntArray\n    private var neuralMaskUsed=false\n    internal val usedNeuralMask:Boolean get()=neuralMaskUsed"),
("val neural=NeuralBalloonEngine.active.get()?.mask(source,w,h)","val neural=if(useNeural)NeuralBalloonEngine.active.get()?.mask(source,w,h) else null"),
("val mask=neural ?: ByteArray(w*h)","neuralMaskUsed=neural!=null\n        val mask=neural ?: ByteArray(w*h)"),
("""val r=median(colors.map{(it ushr 16) and 255})
        val g=median(colors.map{(it ushr 8) and 255})
        val b=median(colors.map{it and 255})""",
"""// Neural masks include ink. Find a dominant paper cluster before testing uniformity.
        val paper=if(neuralMaskUsed) {
            val bins=colors.groupBy {c -> (((c ushr 16) and 255)/32 shl 6) or (((c ushr 8) and 255)/32 shl 3) or ((c and 255)/32)}
            val mode=bins.maxByOrNull{it.value.size}?.value ?:return null
            val mr=median(mode.map{(it ushr 16) and 255})
            val mg=median(mode.map{(it ushr 8) and 255})
            val mb=median(mode.map{it and 255})
            colors.filter{c->maxOf(kotlin.math.abs(((c ushr 16) and 255)-mr),kotlin.math.abs(((c ushr 8) and 255)-mg),kotlin.math.abs((c and 255)-mb))<=50}
        } else colors
        val r=median(paper.map{(it ushr 16) and 255})
        val g=median(paper.map{(it ushr 8) and 255})
        val b=median(paper.map{it and 255})"""),
("if(consistent<colors.size*.70f)return null","if(consistent<colors.size*(if(neuralMaskUsed).50f else .70f))return null")])
edit("NeuralBalloonEngine.kt",[
("if(logits[p]>=0f && logits[p+2]>=0f)1 else 0","if(logits[p]>=0f)1 else 0")])
shutil.copyfile("ci/HybridBalloonDetector.kt",app/"HybridBalloonDetector.kt")
edit("ResilientPageTranslator.kt",[
("val detector=BalloonMaskDetector(bitmap)","val detector=HybridBalloonDetector(bitmap)"),
("val missed=detector.bubbles.filter {","val missed=(detector.bubbles+lines.map{it.bubble}).distinctBy{it.id}.filter {"),
("it.id in suggested || it.id in covered || (it.bounds.width()>=18","it.id<0 || it.id in suggested || it.id in covered || (it.bounds.width()>=18"),
("when {it.id in suggested -> 0;it.id !in covered -> 1;else -> 2}","when {it.id in suggested -> 0;it.id<0 -> 1;it.id in covered -> 2;else -> 3}")])
edit("BubbleTextRenderer.kt",[
("val detector=BalloonMaskDetector(source)","val detector=HybridBalloonDetector(source)"),
("val used=HashSet<Int>()","val used=HashSet<Int>()\n        val usedAreas=ArrayList<Rect>()"),
("if(bubble==null || bubble.id in used) {skip(\"حدود غير محسومة\");continue}","""if(bubble==null || bubble.id in used) {skip("حدود غير محسومة");continue}
            if(usedAreas.any {previous ->
                val r=Rect(previous)
                r.intersect(bubble.bounds) &&
                    r.width().toLong()*r.height()>=.5*minOf(previous.width().toLong()*previous.height(),bubble.bounds.width().toLong()*bubble.bounds.height())
            }) {skip("فقاعة متداخلة سبق رسمها");continue}"""),
("used.add(bubble.id)","used.add(bubble.id)\n            usedAreas.add(Rect(bubble.bounds))")])
edit("ComicTranslateService.kt",[
("NeuralBalloonEngine.active.set(NeuralBalloonEngine(applicationContext))","""try { NeuralBalloonEngine.active.set(NeuralBalloonEngine(applicationContext)) }
            catch(e:Exception){android.util.Log.w("CR-Bubble","Neural initialization failed; geometric fallback",e)}
            catch(e:OutOfMemoryError){android.util.Log.w("CR-Bubble","Neural memory fallback",e)}""")])
edit("ComicReaderActivity.kt",[
("private var preferArabic=false","private var preferArabic=true"),
("ComicTranslateService.start(this,book.id)","preferArabic=true\n            ComicTranslateService.start(this,book.id)"),
("""            else -> "ترجمة"
        }
    }

    private fun prefetch""",
"""            else -> "ترجمة"
        }
        // A progress broadcast arrives after atomic PNG save. Open it when
        // ready instead of leaving the reader on the untranslated original.
        if(preferArabic && !arabicVisible && !pageLoading && !arabicLoading &&
            original!=null && fileFor(book.lastPage).exists())toggleArabic()
    }

    private fun prefetch"""),
("if(processing)status.text=\"هذه الصفحة لم تنته ترجمتها؛ يظهر شريط التقدم أعلاه\"","if(processing){preferArabic=true;status.text=\"هذه الصفحة لم تنته ترجمتها؛ يظهر شريط التقدم أعلاه\"}")])
for name in ("ComicTranslateService.kt","ComicReaderActivity.kt"):
    p=app/name
    p.write_text(p.read_text().replace("v0923","v0924"))
p=root/"app/build.gradle.kts"
s=p.read_text()
s,n=re.subn(r'(\bversionCode\s*=\s*)\d+',r'\g<1>31',s);assert n==1
s,n=re.subn(r'\bversionName\s*=\s*"[^"]+"','versionName = "0.9.24"',s);assert n==1
p.write_text(s)
