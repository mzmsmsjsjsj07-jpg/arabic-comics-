from pathlib import Path
import sys,re,shutil
root=Path(sys.argv[1])
app=root/"app/src/main/java/dev/comictranslate/cr"
p=app/"BubbleTextRenderer.kt"
s=p.read_text()
def edit(old,new):
    global s
    assert s.count(old)==1,(old,s.count(old))
    s=s.replace(old,new)
edit("val area=detector.textArea(bubble,ratio) ?:return@mapNotNull null","""val area=Rect(detector.textArea(bubble,ratio) ?:return@mapNotNull null)
                val inset=ArabicLayoutPolicy.padding(area.width(),area.height())
                area.inset(inset,inset)""")
edit("}.maxByOrNull {it.second.paint.textSize}","""}.maxByOrNull {(_,layout) ->
                ArabicLayoutPolicy.score(layout.paint.textSize,
                    (0 until layout.lineCount).map{layout.getLineWidth(it)})
            }""")
edit('typeface=Typeface.create("sans-serif",Typeface.NORMAL)','typeface=Typeface.create("sans-serif-medium",Typeface.NORMAL)\n                textLocale=java.util.Locale.forLanguageTag("ar")')
edit(".setIncludePad(false)",".setIncludePad(true)")
edit(".setLineSpacing(0f,1.08f)",".setLineSpacing(0f,1.12f)")
edit(".setBreakStrategy(Layout.BREAK_STRATEGY_HIGH_QUALITY)",".setBreakStrategy(Layout.BREAK_STRATEGY_BALANCED)\n                .setHyphenationFrequency(Layout.HYPHENATION_FREQUENCY_NONE)")
p.write_text(s)
shutil.copyfile("ci/ArabicLayoutPolicy.kt",app/"ArabicLayoutPolicy.kt")
t=root/"app/src/test/java/dev/comictranslate/cr/ArabicLayoutPolicyTest.kt"
t.parent.mkdir(parents=True,exist_ok=True)
shutil.copyfile("ci/ArabicLayoutPolicyTest.kt",t)
for name in ("ComicTranslateService.kt","ComicReaderActivity.kt"):
    p=app/name
    p.write_text(p.read_text().replace("v0918","v0919"))
p=root/"app/build.gradle.kts"
s=p.read_text()
s,n=re.subn(r'(\bversionCode\s*=\s*)\d+',r'\g<1>26',s);assert n==1
s,n=re.subn(r'\bversionName\s*=\s*"[^"]+"','versionName = "0.9.19"',s);assert n==1
p.write_text(s)
