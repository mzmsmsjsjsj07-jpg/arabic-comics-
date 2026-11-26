from pathlib import Path
import sys,re
root=Path(sys.argv[1])
app=root/"app/src/main/java/dev/comictranslate/cr"
p=app/"ResilientPageTranslator.kt"
s=p.read_text()
def edit(a,b):
    global s
    assert s.count(a)==1,(a,s.count(a))
    s=s.replace(a,b)
edit("        var unmatched=0","        var unmatched=0\n        val unmatchedRegions=ArrayList<OcrRegion>()")
edit("            if(owner==null)unmatched++","            if(owner==null)unmatchedRegions.add(region)")
edit("""        val missed=detector.bubbles.filter {
            it.id in covered || (it.bounds.width()>=18 &&
                it.bounds.height()>=14 && it.density>=.18f &&
                it.pixelCount>=45 && detector.textLikelihood(it)>.018f)
        }.sortedWith(compareBy<BalloonMaskDetector.Bubble> {it.id !in covered}.thenBy {abs(detector.textLikelihood(it)-.075f)})""","""        // An unmatched page OCR box is positive evidence, even if the
        // heuristic density test rejects a long or dark dialogue.
        val suggested=detector.bubbles.filter {b ->
            unmatchedRegions.any {r ->
                val intersection=Rect(b.bounds)
                intersection.intersect(r.boundingBox) &&
                    intersection.width().toLong()*intersection.height()>=
                    minOf(b.bounds.width().toLong()*b.bounds.height(),
                        r.boundingBox.width().toLong()*r.boundingBox.height())*.20
            } && detector.background(b)!=null
        }.map{it.id}.toHashSet()
        val missed=detector.bubbles.filter {
            it.id in suggested || it.id in covered || (it.bounds.width()>=18 &&
                it.bounds.height()>=14 && it.density>=.18f &&
                it.pixelCount>=45 && detector.textLikelihood(it)>.018f)
        }.sortedWith(compareBy<BalloonMaskDetector.Bubble> {
            when {it.id in suggested -> 0;it.id !in covered -> 1;else -> 2}
        }.thenBy {abs(detector.textLikelihood(it)-.075f)})""")
edit("        val grouped=lines.groupBy {it.bubble.id}","""        // Count an initially unmatched line as recovered only when a focused
        // reading covers the same text, not merely the same rectangle.
        unmatched=unmatchedRegions.count {old ->
            val expected=compactEnglish(old.english)
            val nearby=lines.filter {line ->
                val r=Rect(old.boundingBox)
                r.intersect(line.region.boundingBox) &&
                    r.width().toLong()*r.height()>=
                    line.region.boundingBox.width().toLong()*line.region.boundingBox.height()*.55
            }.sortedWith(compareBy<LocatedLine>{it.region.boundingBox.top}.thenBy{it.region.boundingBox.left})
            val observed=compactEnglish(nearby.joinToString(" "){it.region.english})
            expected.isBlank() || !observed.contains(expected)
        }
        val grouped=lines.groupBy {it.bubble.id}""")
p.write_text(s)
for name in ("ComicTranslateService.kt","ComicReaderActivity.kt"):
    p=app/name
    p.write_text(p.read_text().replace("v0921","v0922"))
p=root/"app/build.gradle.kts"
s=p.read_text()
s,n=re.subn(r'(\bversionCode\s*=\s*)\d+',r'\g<1>29',s);assert n==1
s,n=re.subn(r'\bversionName\s*=\s*"[^"]+"','versionName = "0.9.22"',s);assert n==1
p.write_text(s)
