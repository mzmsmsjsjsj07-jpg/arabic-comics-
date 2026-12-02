"""Apply CR 0.9.28 rendering and memory fixes after the 0.9.27 build patches."""
from pathlib import Path
import sys

root = Path(sys.argv[1])
source = root / "app/src/main/java/dev/comictranslate/cr"


def update(name, replacements):
    path = source / (name + ".kt")
    content = path.read_text()
    for old, new in replacements:
        if content.count(old) != 1:
            raise ValueError(f"Expected one match in {name}: {old!r}")
        content = content.replace(old, new)
    path.write_text(content)


update("BalloonMaskDetector", [
    ("2200f / max(width, height)", "1800f / max(width, height)"),
    (
        "            if(background(b)==null)return@mapNotNull null",
        """            val paper=background(b) ?:return@mapNotNull null
            if(BalloonColorPolicy.dark(paper) && lineOnLightPaper(r))return@mapNotNull null""",
    ),
    (
        "    /** Tiny dark neutral strokes",
        """    // The local source line establishes polarity before mask selection.
    // Black artwork can surround a small white balloon and touch the OCR box.
    private fun lineOnLightPaper(line:Rect):Boolean {
        var light=0
        var samples=0
        for(iy in 0..8)for(ix in 0..12) {
            val x=((line.left+(line.width()-1)*ix/12)*scale).toInt().coerceIn(0,w-1)
            val y=((line.top+(line.height()-1)*iy/8)*scale).toInt().coerceIn(0,h-1)
            if(BalloonColorPolicy.luma(colorPixels[y*w+x])>=155)light++
            samples++
        }
        return light*5>=samples*2
    }

    /** Tiny dark neutral strokes""",
    ),
])

update("ResilientPageTranslator", [
    (
        "        val recheckedBalloons:Int=0\n    )",
        """        val recheckedBalloons:Int=0
    ) {
        internal var detector:HybridBalloonDetector?=null
    }""",
    ),
    (
        "        val detector=HybridBalloonDetector(bitmap)\n        val original=ocr.pageEvidence(bitmap)",
        "        val original=ocr.pageEvidence(bitmap)\n        val detector=HybridBalloonDetector(bitmap)",
    ),
    (
        "            it.id<0 || it.id in suggested || it.id in covered || (it.bounds.width()>=18",
        "            it.id in suggested || it.id in covered || (it.bounds.width()>=18",
    ),
    (
        "when {it.id in suggested -> 0;it.id<0 -> 1;it.id in covered -> 2;else -> 3}",
        "when {it.id in suggested -> 0;it.id !in covered -> 1;else -> 2}",
    ),
    ("missed.take(80)", "missed.take(44)"),
    ("1100f/maxOf(crop.width,crop.height)).coerceIn(1f,4f)",
     "700f/maxOf(crop.width,crop.height)).coerceIn(1f,3f)"),
    (
        """            val crop=detector.isolatedCrop(bitmap,items.first().bubble)
            val specialist=try {normalized(ocr.readDialogue(crop))}
                catch(e:Exception){android.util.Log.w("CR-OCR","Baberu fallback",e);""}
                catch(e:OutOfMemoryError){""}
                finally {if(crop!==bitmap)crop.recycle()}
            val text=chooseDialogue(lineText,specialist)""",
        "            val text=lineText",
    ),
    ("            unmatched,rescanned)", "            unmatched,rescanned).also {it.detector=detector}"),
    (
        """    fun hasEnglishInk(bitmap:Bitmap):Boolean {
        val ratio=(760f/maxOf(bitmap.width,bitmap.height)).coerceIn(1f,2.5f)""",
        """    internal fun hasEnglishInk(bitmap:Bitmap,sourceEnglish:String):Boolean {
        val ratio=(480f/maxOf(bitmap.width,bitmap.height)).coerceIn(1f,2f)""",
    ),
    (
        """            ocr.recognizeFocused(enlarged).any {
                val letters=it.english.count {c -> c in 'A'..'Z' || c in 'a'..'z'}
                (letters>=3 && it.confidence>=.53f) || (letters==2 && it.confidence>=.82f)
            }""",
        """            val expected=compactEnglish(sourceEnglish).split(' ').toSet()
            ocr.recognizeFocused(enlarged).any {
                val observed=compactEnglish(it.english).split(' ').filter {word -> word.length>=2}
                val matching=observed.any {word -> word in expected}
                (matching && it.confidence>=.55f) ||
                    (observed.count {word -> word.length>=3}>=2 && it.confidence>=.82f)
            }""",
    ),
])
path = source / "ResilientPageTranslator.kt"
content = path.read_text()
start = content.index("    private fun chooseDialogue(")
end = content.index("    private fun compactEnglish(", start)
path.write_text(content[:start] + content[end:])

update("BubbleTextRenderer", [
    (
        """        residualCheck:((Bitmap)->Boolean)?=null
    ):Result {
        val out=source.copy(Bitmap.Config.ARGB_8888,true)
        val detector=HybridBalloonDetector(source)""",
        """        residualCheck:((Bitmap,String)->Boolean)?=null
    ):Result=renderPage(source,items,typeface,residualCheck,HybridBalloonDetector(source)){false}

    internal fun renderPage(
        source:Bitmap,items:List<PageCandidate>,typeface:Typeface,
        residualCheck:((Bitmap,String)->Boolean)?,detector:HybridBalloonDetector,
        cancelled:()->Boolean
    ):Result {
        val out=source.copy(Bitmap.Config.ARGB_8888,true)""",
    ),
    ("        for(item in items) {", "        for(item in items) {\n            if(cancelled())break"),
    ("                    typeface,residualCheck)",
     "                    typeface,item.translation.sourceEnglish,residualCheck)"),
    ("        typeface:Typeface,residualCheck:((Bitmap)->Boolean)?",
     "        typeface:Typeface,sourceEnglish:String,residualCheck:((Bitmap,String)->Boolean)?"),
    (
        "            if(usedAreas.any {Rect.intersects(it,drawBounds)})return@mapNotNull null",
        """            // A rectangle elsewhere in the same mask is not a valid home
            // for this line. Even large connected components must stay anchored.
            if(!area.contains(inkBounds.centerX(),inkBounds.centerY()) ||
                usedAreas.any {Rect.intersects(it,drawBounds)})return@mapNotNull null""",
    ),
    ("                residualCheck(preview)", "                residualCheck(preview,sourceEnglish)"),
    ("            canvas.clipRect(area)", "            canvas.clipRect(drawBounds)\n            canvas.clipRect(area)"),
    ("max(14f,pageSize*.007f)", "max(10f,pageSize*.0055f)"),
])

update("ComicTranslateService", [
    ("ComicLibrary.page(applicationContext,book,i,2600)", "ComicLibrary.page(applicationContext,book,i,2048)"),
    (
        "val picture=BubbleTextRenderer.render(src,result.candidates,typeface,analyzer::hasEnglishInk)",
        """val picture=BubbleTextRenderer.renderPage(src,result.candidates,typeface,
                                    analyzer::hasEnglishInk,checkNotNull(result.detector),cancelled::get)""",
    ),
    (
        """                } catch(error:Exception) {
                    if(cancelled.get()) break""",
        """                } catch(memory:OutOfMemoryError) {
                    android.util.Log.e("CR-Translate","Insufficient memory on page "+(i+1),memory)
                    val reason="الذاكرة لم تكفِ لترجمة هذه الصفحة"
                    getSharedPreferences(PAGE_PREFS,MODE_PRIVATE).edit()
                        .putString(book.id+"."+i+".failure",reason).commit()
                    update(book.id,"paused",processed,book.count,painted,errors+1,
                        reason+" · الصفحة "+(i+1))
                    return
                } catch(error:Exception) {
                    if(cancelled.get()) break""",
    ),
    (
        '        } catch(error:Exception) {\n            val message="تعذرت الترجمة: "',
        """        } catch(memory:OutOfMemoryError) {
            android.util.Log.e("CR-Translate","Translation memory limit",memory)
            update(book.id,"paused",processed,book.count,painted,errors+1,
                "توقفت الترجمة بسبب الذاكرة. يمكن استكمال الصفحات المتبقية.")
        } catch(error:Exception) {
            val message="تعذرت الترجمة: " """.rstrip(),
    ),
])

update("OpusOnnxBackend", [
    (
        """                                    dec.run(args).use { result ->
                                        @Suppress("UNCHECKED_CAST")
                                        val logits=result[0].value as Array<Array<FloatArray>>
                                        val values=logits[0].last()
                                        var best=0
                                        for(i in 1 until values.size)
                                            if(values[i]>values[best])best=i""",
        """                                    dec.run(args,setOf("logits")).use { result ->
                                        val tensor=result[0] as OnnxTensor
                                        val vocabulary=tensor.info.shape.last().toInt()
                                        val logits=tensor.floatBuffer
                                        logits.position(logits.limit()-vocabulary)
                                        var best=0
                                        var score=logits.get()
                                        for(i in 1 until vocabulary) {
                                            val candidate=logits.get()
                                            if(candidate>score) {
                                                score=candidate
                                                best=i
                                            }
                                        }""",
    ),
])

for name in ("ComicTranslateService", "ComicReaderActivity"):
    path = source / (name + ".kt")
    path.write_text(path.read_text().replace("v0927", "v0928"))
gradle = root / "app/build.gradle.kts"
gradle.write_text(gradle.read_text().replace(".preview27", ".preview28")
                  .replace("0.9.27", "0.9.28").replace("versionCode = 34", "versionCode = 35"))
