from pathlib import Path
import sys,shutil,re
root=Path(sys.argv[1])
app=root/"app/src/main/java/dev/comictranslate/cr"
p=app/"BubbleTextRenderer.kt"
s=p.read_text()
def edit(a,b):
    global s
    assert s.count(a)==1,(a,s.count(a))
    s=s.replace(a,b)
edit("""            val fit=listOf(0f,.65f,1f,1.4f,2f,3f).mapNotNull {ratio ->
                val area=Rect(detector.textArea(bubble,ratio) ?:return@mapNotNull null)
                val inset=ArabicLayoutPolicy.padding(area.width(),area.height())
                area.inset(inset,inset)
                val lay=typeset(text,area.width(),area.height(),max(source.width,source.height),background)""",
"""            val fit=ArabicLayoutSearch.aspects.mapNotNull {ratio ->
                detector.textArea(bubble,ratio)?.let{Rect(it)}
            }.distinct().mapNotNull {area ->
                val inset=ArabicLayoutPolicy.padding(area.width(),area.height())
                area.inset(inset,inset)
                val lay=typeset(text,area.width(),area.height(),max(source.width,source.height),background)""")
edit("""        var size=min(pageSize*.026f,max(13f,height*.52f))
        while(size>=max(7f,pageSize*.0045f)) {""",
"""        return ArabicLayoutSearch.largest(ArabicLayoutSearch.minSize(pageSize),
            ArabicLayoutSearch.maxSize(pageSize,height)) {size ->""")
edit(".setLineSpacing(0f,1.12f)",".setLineSpacing(0f,1.04f)")
edit("""            if(lay.height<=height && lay.lineCount<=16 && (0 until lay.lineCount).all { lay.getLineWidth(it)<=width })return lay
            size-=.75f
        }
        return null""",
"""            lay.takeIf {
                it.height<=height && it.lineCount in 1..16 &&
                it.getLineEnd(it.lineCount-1)==text.length &&
                (0 until it.lineCount).all {line -> it.getLineLeft(line)>=-.5f &&
                    it.getLineRight(line)<=width+.5f && it.getLineWidth(line)<=width }
            }
        }""")
p.write_text(s)
shutil.copyfile("ci/ArabicLayoutSearch.kt",app/"ArabicLayoutSearch.kt")
t=root/"app/src/test/java/dev/comictranslate/cr/ArabicLayoutSearchTest.kt"
t.parent.mkdir(parents=True,exist_ok=True)
shutil.copyfile("ci/ArabicLayoutSearchTest.kt",t)
for name in ("ComicTranslateService.kt","ComicReaderActivity.kt"):
    p=app/name
    p.write_text(p.read_text().replace("v0924","v0925"))
p=root/"app/build.gradle.kts"
s=p.read_text()
s,n=re.subn(r'(\bversionCode\s*=\s*)\d+',r'\g<1>32',s);assert n==1
s,n=re.subn(r'\bversionName\s*=\s*"[^"]+"','versionName = "0.9.25"',s);assert n==1
p.write_text(s)
