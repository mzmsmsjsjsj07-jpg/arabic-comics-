from pathlib import Path
import sys, re, shutil
root=Path(sys.argv[1])
app=root/"app/src/main/java/dev/comictranslate/cr"
def edit(p,old,new):
    s=p.read_text()
    assert s.count(old)==1,(str(p),old[:80],s.count(old))
    p.write_text(s.replace(old,new))
shutil.copyfile("ci/HybridQuality.kt",app/"HybridQuality.kt")
test=root/"app/src/test/java/dev/comictranslate/cr/HybridQualityTest.kt"
test.parent.mkdir(parents=True,exist_ok=True)
shutil.copyfile("ci/HybridQualityTest.kt",test)
edit(app/"InkCleanup.kt","        return Result(output,end,outside)",
"""        LocalPaperRestore.restore(source,output,visited,safe,w,h,background)
        return Result(output,end,outside)""")
edit(app/"OpusOnnxBackend.kt",
"            dialogueCache.getOrTranslate(english) { CompleteDialogue.translate(it,::translateComplete) }",
"""            dialogueCache.getOrTranslate(english) { input ->
                val first=CompleteDialogue.translate(input,::translateComplete)
                if(HybridQuality.acceptable(input,first)) first else {
                    val words=input.trim().split(Regex("\\\\s+"))
                    check(words.size>=6){"مخرجات ترجمة غير صالحة"}
                    val middle=CompleteDialogue.splitPoint(words)
                    val left=words.take(middle).joinToString(" ")
                    val right=words.drop(middle).joinToString(" ")
                    val a=CompleteDialogue.translate(left,::translateComplete)
                    val b=CompleteDialogue.translate(right,::translateComplete)
                    check(HybridQuality.acceptable(left,a) && HybridQuality.acceptable(right,b) &&
                        HybridQuality.acceptable(input,"$a $b")){"تعذر استرجاع ترجمة سليمة"}
                    "$a $b"
                }
            }""")
for name in ("ComicTranslateService.kt","ComicReaderActivity.kt"):
    p=app/name
    p.write_text(p.read_text().replace("v0925","v0926"))
p=root/"app/build.gradle.kts"
edit(p,"versionCode = 32","versionCode = 33")
edit(p,'versionName = "0.9.25"','versionName = "0.9.26"')
