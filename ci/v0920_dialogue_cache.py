from pathlib import Path
import sys,re,shutil
root=Path(sys.argv[1])
app=root/"app/src/main/java/dev/comictranslate/cr"
p=app/"OpusOnnxBackend.kt"
s=p.read_text()
def edit(old,new):
    global s
    assert s.count(old)==1,(old,s.count(old))
    s=s.replace(old,new)
edit("    private val closed = AtomicBoolean()","    private val closed = AtomicBoolean()\n    private val dialogueCache=DialogueCache()")
edit("            CompleteDialogue.translate(english,::translateComplete)","            dialogueCache.getOrTranslate(english) { CompleteDialogue.translate(it,::translateComplete) }")
edit("                ready=false","                ready=false\n                dialogueCache.clear()")
p.write_text(s)
shutil.copyfile("ci/DialogueCache.kt",app/"DialogueCache.kt")
t=root/"app/src/test/java/dev/comictranslate/cr/DialogueCacheTest.kt"
t.parent.mkdir(parents=True,exist_ok=True)
shutil.copyfile("ci/DialogueCacheTest.kt",t)
p=root/"app/build.gradle.kts"
s=p.read_text()
s,n=re.subn(r'(\bversionCode\s*=\s*)\d+',r'\g<1>27',s);assert n==1
s,n=re.subn(r'\bversionName\s*=\s*"[^"]+"','versionName = "0.9.20"',s);assert n==1
p.write_text(s)
