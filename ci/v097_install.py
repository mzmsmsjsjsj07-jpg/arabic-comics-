from pathlib import Path
import sys,re,shutil,subprocess
root=Path(sys.argv[1])
app=root/"app/src/main/java/dev/comictranslate/cr"
bot=root/"comicbot/src/main/java/dev/comictranslate/bot/android"
def edit(p,old,new):
    s=p.read_text()
    assert s.count(old)==1,(p.name,old[:100],s.count(old))
    p.write_text(s.replace(old,new))
# Vendor official SDK source at a fixed revision, without its demo app.
vendor=Path("paddle-v6-sdk")
subprocess.run(["git","init",str(vendor)],check=True)
subprocess.run(["git","-C",str(vendor),"fetch","--depth=1","https://github.com/PaddlePaddle/PaddleOCR.git","dab3fe35379033fdcb2d0e9572fac0b36c9a9ebf"],check=True)
subprocess.run(["git","-C",str(vendor),"checkout","--detach","FETCH_HEAD"],check=True)
src=vendor/"deploy/ppocr-android/ppocr-sdk/src/main/java/com/paddle/ocr"
dst=root/"comicbot/src/main/java/com/paddle/ocr"
shutil.copytree(src,dst,dirs_exist_ok=True)
assets=root/"comicbot/src/main/assets"
assets.mkdir(parents=True,exist_ok=True)
shutil.copyfile(vendor/"LICENSE",assets/"PaddleOCR-LICENSE.txt")
shutil.copyfile("ci/v097/EnglishPageOcr.kt",bot/"EnglishPageOcr.kt")
shutil.copyfile("ci/v097/BaberuReader.kt",bot/"BaberuReader.kt")
shutil.copyfile("ci/v097/OcrEvidencePolicy.kt",bot/"OcrEvidencePolicy.kt")
policy_test=root/"app/src/test/java/dev/comictranslate/cr/OcrEvidencePolicyTest.kt"
policy_test.parent.mkdir(parents=True,exist_ok=True)
shutil.copyfile("ci/v097/OcrEvidencePolicyTest.kt",policy_test)
# Use existing Kotlin/Android plugin and ONNX version. No ML Kit text dependency.
g=root/"comicbot/build.gradle.kts"
s=g.read_text()
s=re.sub(r'(?m)^.*(?:com\.google\.mlkit:text-recognition|com\.google\.android\.gms:play-services-mlkit-text-recognition).*\n','',s)
assert "dependencies {" in s
s=s.replace("dependencies {",'''dependencies {
    implementation("com.microsoft.onnxruntime:onnxruntime-android:1.24.3")
    implementation("org.opencv:opencv:4.12.0")
    implementation("org.jetbrains.kotlinx:kotlinx-coroutines-android:1.8.1")
    implementation("com.google.android.gms:play-services-tasks:18.2.0")''',1)
g.write_text(s)
g=root/"app/build.gradle.kts"
s=g.read_text()
s=re.sub(r'(?m)^.*(?:com\.google\.mlkit:text-recognition|com\.google\.android\.gms:play-services-mlkit-text-recognition).*\n','',s)
s=s.replace("android {",'android {\n    packaging.jniLibs.pickFirsts.add("**/libc++_shared.so")',1)
s=re.sub(r'(\bversionCode\s*=\s*)\d+',r'\g<1>14',s)
s=re.sub(r'\bversionName\s*=\s*"[^"]+"','versionName = "0.9.7"',s)
g.write_text(s)
edit(bot/"ComicPageAnalyzer.kt","private val ocr: EnglishPageOcr = EnglishPageOcr()","private val ocr: EnglishPageOcr")
edit(app/"ComicReaderActivity.kt","analyzer=ComicPageAnalyzer(bot)","analyzer=ComicPageAnalyzer(bot,dev.comictranslate.bot.android.EnglishPageOcr(applicationContext))")
edit(app/"ResilientPageTranslator.kt","private val ocr:EnglishPageOcr=EnglishPageOcr()","private val ocr:EnglishPageOcr")
p=app/"MainActivity.kt"
s=p.read_text().replace("import dev.comictranslate.bot.android.SupplementalEnglishOcr\n","")
s=s.replace("        val supplement = optionalPaddle()\n        paddleEnabled = supplement != null","        paddleEnabled = true")
s=s.replace("EnglishPageOcr(supplemental = supplement)","EnglishPageOcr(applicationContext)")
a=s.index("    private fun optionalPaddle()")
b=s.index("    private fun dip(",a)
s=s[:a]+s[b:]
s=s.replace("ML Kit؛ PaddleOCR اختياري","PaddleOCR + Baberu")
p.write_text(s)
edit(app/"ComicTranslateService.kt","analyzer=ResilientPageTranslator(bot)","analyzer=ResilientPageTranslator(bot,EnglishPageOcr(applicationContext))")
edit(app/"ComicTranslateService.kt","val verifier=EnglishPageOcr()","val verifier=EnglishPageOcr(applicationContext)")
p=app/"ResilientPageTranslator.kt"
edit(p,"val original=Tasks.await(ocr.recognize(bitmap))","val original=ocr.pageEvidence(bitmap)")
edit(p,"val parts=try {Tasks.await(ocr.recognize(large))}","val parts=try {ocr.recognizeFocused(large)}")
edit(p,"} finally {crop.recycle()}","} finally {if(crop!==bitmap)crop.recycle()}")
# Choose whole-balloon specialist output only when it agrees with line evidence.
# Preserve original coordinates and every known ink region. A failed specialist
# must never suppress a working Paddle transcription.
edit(p,"val text=filtered.joinToString(\" \") {normalized(it.english)}",'''val lineText=filtered.joinToString(" ") {normalized(it.english)}
            val bounds=items.first().bubble.bounds
            val crop=Bitmap.createBitmap(bitmap,bounds.left,bounds.top,bounds.width(),bounds.height())
            val specialist=try {normalized(ocr.readDialogue(crop))}
                catch(e:Exception){android.util.Log.w("CR-OCR","Baberu fallback",e);""}
                catch(e:OutOfMemoryError){""}
                finally {if(crop!==bitmap)crop.recycle()}
            val text=chooseDialogue(lineText,specialist)''')
anchor="    private fun compactEnglish(s:String)"
edit(p,anchor,'''    private fun chooseDialogue(lines:String,whole:String):String {
        if(whole.isBlank() || whole.any {it.isLetter() &&
            Character.UnicodeScript.of(it.code)!=Character.UnicodeScript.LATIN})return lines
        val a=compactEnglish(lines)
        val b=compactEnglish(whole)
        if(a.isBlank() || b.length<a.length*.75 || b.length>a.length*2+12)return lines
        val words=a.split(' ').filter {it.length>=2}
        val observed=b.split(' ').toSet()
        val shared=words.count {it in observed}
        return if(words.isEmpty() || shared.toFloat()/words.size>=.6f)whole else lines
    }

'''+anchor)
# Keep original 0.9.2 verified mask, but reduce matching and layout rejection.
p=app/"BalloonMaskDetector.kt"
s=p.read_text().replace("brightness>=182 && chroma<=52","brightness>=166 && chroma<=85")
s=s.replace("density>=.24f && bw.toFloat()/bh in .35f..9.0f","density>=.18f && bw.toFloat()/bh in .35f..9.0f")
s=s.replace("if(best.value<max(12,samples/5))return null","if(best.value<max(7,samples/11))return null")
s=s.replace("if(area.width()<r.width()*1.04f || area.height()<r.height()*1.04f)return null","if(area.width()<r.width()*.92f || area.height()<r.height()*.92f)return null")
p.write_text(s)
p=app/"BubbleTextRenderer.kt"
s=p.read_text()
s=s.replace("val bubble=detector.match(item.bounds)","val inkOwners=item.ocrInkBounds.ifEmpty {listOf(item.bounds)}.map {detector.match(it)}\n            val bubble=inkOwners.firstOrNull()?.takeIf {b -> inkOwners.all {it?.id==b.id}}")
s=s.replace("if(light.size<max(5,pixels.size/12))","if(light.size<max(3,pixels.size/40))")
s=s.replace("if(count==0 || outsideInk>max(2,count/16))","if(count==0 || outsideInk>max(6,count/2))")
s=s.replace("minOf(r,g,b)>=182","minOf(r,g,b)>=155").replace("maxOf(r,g,b)-minOf(r,g,b)<=52","maxOf(r,g,b)-minOf(r,g,b)<=85")
p.write_text(s)
for name in ("ComicTranslateService.kt","ComicReaderActivity.kt"):
    p=app/name
    p.write_text(p.read_text().replace("v092","v097"))
# Download every required model during CI, not on the user's phone.
from urllib.parse import quote
def get(repo,rev,name,dest):
    # Request identity encoding. Do not use the httpx2 Brotli decoder:
    # the earlier source-bundle stage deliberately pins Brotli 1.1.0.
    url="https://huggingface.co/"+quote(repo,safe="/")+"/resolve/"+quote(rev,safe="")+"/"+quote(name,safe="/")
    dest.parent.mkdir(parents=True,exist_ok=True)
    temp=dest.with_name(dest.name+".part")
    try:
        subprocess.run(["curl","--fail","--location","--silent","--show-error",
            "--retry","4","--retry-delay","2","--connect-timeout","30",
            "--max-time","600","--header","Accept-Encoding: identity",
            "--output",str(temp),url],check=True)
        assert temp.stat().st_size>0, f"Empty download: {name}"
        with temp.open("rb") as f:
            header=f.read(256)
        assert not header.startswith(b"version https://git-lfs.github.com/spec/"),f"Git LFS pointer instead of {name}"
        assert not header.lstrip().lower().startswith((b"<!doctype html",b"<html")),f"HTML instead of {name}"
        if name.endswith(".onnx"):
            assert temp.stat().st_size>1024,f"Invalid ONNX size: {name}"
        temp.replace(dest)
        print(f"Verified download: {repo}/{name} ({dest.stat().st_size} bytes)",flush=True)
    finally:
        temp.unlink(missing_ok=True)
for part in ("det","rec"):
    repo="PaddlePaddle/PP-OCRv6_small_"+part+"_onnx"
    get(repo,"main","inference.onnx",assets/"models"/part/"inference.onnx")
    if part=="rec":
        get(repo,"main","inference.yml",assets/"models"/part/"inference.yml")
for name in ("vision_int4.onnx","decoder_prefill_int8.onnx","decoder_step_int8.onnx"):
    get("genshiai-daichi/baberu-ocr","b986843","onnx/"+name,assets/"baberu"/name)
get("genshiai-daichi/baberu-ocr","b986843","tokenizer/vocab.json",assets/"baberu/vocab.json")
get("genshiai-daichi/baberu-ocr","b986843","LICENSE",assets/"baberu/LICENSE.txt")
get("genshiai-daichi/baberu-ocr","b986843","onnx_infer.py",Path("ci/v097/reference_infer.py"))
(assets/"baberu/NOTICE.txt").write_text("Baberu OCR v1.2, Apache-2.0. Trained using Manga109-s, Manga109-v2026 annotations and COO labels. Model source: https://huggingface.co/genshiai-daichi/baberu-ocr. No training images are bundled.")
print("CR 0.9.7: replaced ML Kit text recognition with bundled PaddleOCR and Baberu")
