"""Install a cooperative native OCR deadline and let later pages continue."""
from pathlib import Path
import shutil
import sys

root = Path(sys.argv[1])
app = root / "app/src/main/java/dev/comictranslate/cr"
comicbot = root / "comicbot/src/main/java"
paddle = comicbot / "com/paddle/ocr"


def replace(path, old, new):
    source = path.read_text()
    if source.count(old) != 1:
        raise ValueError(f"{path}: expected exactly one occurrence of {old!r}")
    path.write_text(source.replace(old, new))


shutil.copyfile(Path(__file__).with_name("OcrInferenceDeadline.kt"),
                paddle / "engine/OcrInferenceDeadline.kt")
replace(paddle / "EngineConfig.kt",
        "    val numThreads: Int = 4,",
        "    val numThreads: Int = 4,\n    val inferenceTimeoutMs: Long = 60_000,")
replace(paddle / "engine/ORTSessionManager.kt",
        "                session.run(mapOf(inputName to tensor))",
        """                OcrInferenceDeadline.run(modelName, config.inferenceTimeoutMs) { options ->
                    session.run(mapOf(inputName to tensor), options)
                }
            } catch (timeout: OcrInferenceTimeout) {
                throw timeout""")

ocr = comicbot / "dev/comictranslate/bot/android/EnglishPageOcr.kt"
replace(ocr, "import com.paddle.ocr.EngineConfig",
        "import com.paddle.ocr.EngineConfig\nimport com.paddle.ocr.engine.OcrInferenceTimeout")
replace(ocr, """        val all=scan(bitmap).toMutableList()
        if(max(bitmap.width,bitmap.height)>1000) {""",
        """        val tiled=max(bitmap.width,bitmap.height)>1000
        val all=try {
            scan(bitmap).toMutableList()
        } catch(timeout:OcrInferenceTimeout) {
            if(!tiled)throw timeout
            android.util.Log.w("CR-OCR","Whole-page inference timed out; reading tiles",timeout)
            mutableListOf<OcrRegion>()
        }
        if(tiled) {""")

translator = app / "ResilientPageTranslator.kt"
replace(translator, "import com.google.android.gms.tasks.Tasks",
        "import com.google.android.gms.tasks.Tasks\nimport com.paddle.ocr.engine.OcrInferenceTimeout")
replace(translator, "        var rescanned=0",
        "        var rescanned=0\n        var focusedOcrTimedOut=false")
replace(translator, "        unmatched+=unresolved",
        "        unmatched+=unresolved\n        if(focusedOcrTimedOut && unresolved==0)unmatched++")
replace(translator, """            } catch(error:OutOfMemoryError) {
                // Large spreads""",
        """            } catch(timeout:OcrInferenceTimeout) {
                android.util.Log.w("CR-OCR","Stopping focused OCR; retaining page evidence",timeout)
                focusedOcrTimedOut=true
                break
            } catch(error:OutOfMemoryError) {
                // Large spreads""")

service = app / "ComicTranslateService.kt"
replace(service, "import com.google.android.gms.tasks.Tasks",
        "import com.google.android.gms.tasks.Tasks\nimport com.paddle.ocr.engine.OcrInferenceTimeout")
replace(service, """                } catch(timeout:java.util.concurrent.TimeoutException) {
                    android.util.Log.w("CR-Translate","Translation timed out on page "+(i+1),timeout)""",
        """                } catch(timeout:OcrInferenceTimeout) {
                    android.util.Log.w("CR-Translate","Paddle OCR timed out on page "+(i+1),timeout)
                    pageFailure="استغرقت قراءة النص في هذه الصفحة وقتًا طويلًا"
                    if(target.exists())partialPages++ else errors++
                } catch(timeout:java.util.concurrent.TimeoutException) {
                    android.util.Log.w("CR-Translate","Translation timed out on page "+(i+1),timeout)""")
replace(service, """                                    val residualFree=renderedAll && !hasResidualEnglish(
                                        picture.bitmap,result.candidates,analyzer)""",
        """                                    val residualFree=renderedAll && try {
                                        !hasResidualEnglish(picture.bitmap,result.candidates,analyzer)
                                    } catch(timeout:OcrInferenceTimeout) {
                                        android.util.Log.w("CR-OCR","Unable to verify translated page "+(i+1),timeout)
                                        pageDetail+="، تعذّر فحص النص المتبقي"
                                        false
                                    }""")

gradle = root / "app/build.gradle.kts"
replace(gradle, "versionName = \"0.9.29\"", "versionName = \"0.9.30\"")
replace(gradle, "versionCode = 36", "versionCode = 37")
replace(gradle, "CR ComicBot 0.9.29", "CR ComicBot 0.9.30")
replace(gradle, ".preview29", ".preview30")
