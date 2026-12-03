package dev.comictranslate.cr

import android.graphics.Bitmap
import android.graphics.BitmapFactory
import android.os.SystemClock
import android.util.Log
import androidx.test.ext.junit.runners.AndroidJUnit4
import androidx.test.platform.app.InstrumentationRegistry
import com.google.android.gms.tasks.Tasks
import dev.comictranslate.bot.android.AndroidComicBot
import dev.comictranslate.bot.android.EnglishPageOcr
import org.junit.Assert.*
import org.junit.Test
import org.junit.runner.RunWith
import java.util.concurrent.TimeUnit

@RunWith(AndroidJUnit4::class)
class OfflineOcrDeviceTest {
    private val instrumentation=InstrumentationRegistry.getInstrumentation()
    private val target=instrumentation.targetContext
    private fun fixture(name:String):Bitmap =
        instrumentation.context.assets.open(name).use { BitmapFactory.decodeStream(it) }
    private fun normalized(s:String)=s.uppercase().filter{it.isLetterOrDigit()}

    @Test fun paddleReadsTwoLinesAndReturnsTheirLocations() {
        val bitmap=fixture("ocr-page.png")
        try {
            EnglishPageOcr(target).use {ocr ->
                val start=SystemClock.elapsedRealtime()
                val lines=ocr.pageEvidence(bitmap)
                Log.i("CR-DEVICE-TEST","Paddle regions="+lines.map{it.english+" "+it.boundingBox}+
                    " ms="+(SystemClock.elapsedRealtime()-start))
                for(expected in listOf("HELLO THERE","KEEP GOING")) {
                    val region=lines.firstOrNull{normalized(it.english)==normalized(expected)}
                    assertNotNull("Missing line: "+expected,region)
                    val r=region!!.boundingBox
                    assertTrue(r.width()>0 && r.height()>0 && r.left>=0 && r.top>=0 &&
                        r.right<=bitmap.width && r.bottom<=bitmap.height)
                }
            }
        } finally {bitmap.recycle()}
    }


    @Test fun paddleTerminatesOversizedInferenceAndReleasesItsSession() {
        val bitmap=fixture("ocr-page.png")
        val large=Bitmap.createScaledBitmap(bitmap,1280,1280,true)
        try {
            check(org.opencv.android.OpenCVLoader.initLocal())
            kotlinx.coroutines.runBlocking {
                val engine=com.paddle.ocr.PaddleOCR.create(
                    target, com.paddle.ocr.PaddleOCRConfig(),
                    com.paddle.ocr.EngineConfig(numThreads=2,inferenceTimeoutMs=1)
                )
                try {
                    val failure=runCatching { engine.recognize(large) }.exceptionOrNull()
                    assertTrue("Expected an OCR deadline, got " + failure,
                        failure is com.paddle.ocr.engine.OcrInferenceTimeout)
                } finally {
                    engine.release()
                }
            }
        } finally {
            large.recycle()
            bitmap.recycle()
        }
    }

    @Test fun baberuRunsDirectlyWithoutPaddleFallback() {
        val bitmap=fixture("ocr-dialogue.png")
        try {
            EnglishPageOcr(target).use {ocr ->
                val start=SystemClock.elapsedRealtime()
                val answer=ocr.readDialogue(bitmap)
                Log.i("CR-DEVICE-TEST","Baberu: "+answer+" ms="+(SystemClock.elapsedRealtime()-start))
                assertEquals("HELLOTHERE",normalized(answer))
            }
        } finally {bitmap.recycle()}
    }

    @Test fun twoBalloonPageUsesActualOfflineTranslationAndSafeRendering() {
        val engine=NeuralBalloonEngine(target)
        NeuralBalloonEngine.active.set(engine)
        val bitmap=fixture("ocr-page.png")
        val bot=AndroidComicBot(target,PackagedOpusBackend(target))
        try {
            Tasks.await(bot.prepareModel(false),120,TimeUnit.SECONDS)
            ResilientPageTranslator(bot,EnglishPageOcr(target)).use {analyzer ->
                val start=SystemClock.elapsedRealtime()
                val result=analyzer.analyze(bitmap,{false},{_,_->})
                Log.i("CR-DEVICE-TEST","Page detected="+result.detected+" translated="+result.translated+
                    " failed="+result.failed+" unmatched="+result.unassignedEnglish+" error="+result.firstFailure)
                assertEquals("Each separate balloon must be detected",2,result.detected)
                assertEquals("Both balloons must translate",2,result.translated)
                val picture=BubbleTextRenderer.render(bitmap,result.candidates)
                try {
                    Log.i("CR-DEVICE-TEST","Painted="+picture.painted+" skipped="+picture.skipped+
                        " reasons="+picture.reasons+" ms="+(SystemClock.elapsedRealtime()-start))
                    assertEquals("Both balloons must render",2,picture.painted)
                    assertEquals(0,picture.skipped)
                    val detector=HybridBalloonDetector(bitmap)
                    val bounds=result.candidates.map {candidate ->
                        detector.match(candidate.ocrInkBounds.firstOrNull() ?:candidate.bounds)
                    }
                    assertTrue(bounds.all {it!=null})
                    val masks=bounds.filterNotNull()
                    var changes=0
                    for(y in 0 until bitmap.height)for(x in 0 until bitmap.width) {
                        if(bitmap.getPixel(x,y)!=picture.bitmap.getPixel(x,y)) {
                            changes++
                            assertTrue("Changed pixel outside approved balloon: $x,$y",
                                masks.any{detector.contains(it,x,y)})
                        }
                    }
                    assertTrue(changes>0)
                } finally {picture.bitmap.recycle()}
            }
        } finally {try {bot.close();bitmap.recycle()} finally {NeuralBalloonEngine.active.remove();engine.close()}}
    }

    @Test fun paleBubbleOnBlackPanelKeepsArabicInsideTheOriginalBalloon() {
        val bitmap=Bitmap.createBitmap(600,360,Bitmap.Config.ARGB_8888)
        val canvas=android.graphics.Canvas(bitmap)
        canvas.drawColor(android.graphics.Color.BLACK)
        val paint=android.graphics.Paint(android.graphics.Paint.ANTI_ALIAS_FLAG)
        val bubble=android.graphics.RectF(295f,70f,495f,175f)
        paint.color=android.graphics.Color.WHITE
        canvas.drawOval(bubble,paint)
        paint.color=android.graphics.Color.BLACK
        paint.textSize=30f
        canvas.drawText("HERE?",348f,134f,paint)
        val line=android.graphics.Rect(346,109,444,139)
        val item=dev.comictranslate.bot.android.PageCandidate(line,
            dev.comictranslate.bot.core.TranslationResult("HERE?","هنا؟",
                dev.comictranslate.bot.core.ReviewStatus.NEEDS_REVIEW),1,.98f,"",listOf(line))
        val rendered=BubbleTextRenderer.render(bitmap,listOf(item),
            target.resources.getFont(R.font.noto_sans_arabic_regular))
        try {
            assertEquals(rendered.reasons.toString(),1,rendered.painted)
            var modified=0
            for(y in 0 until bitmap.height)for(x in 0 until bitmap.width) {
                if(bitmap.getPixel(x,y)!=rendered.bitmap.getPixel(x,y)) {
                    val dx=(x+.5f-bubble.centerX())/(bubble.width()/2)
                    val dy=(y+.5f-bubble.centerY())/(bubble.height()/2)
                    assertTrue("Modified artwork at $x,$y",dx*dx+dy*dy<=1f)
                    modified++
                }
            }
            assertTrue(modified>0)
        } finally {
            bitmap.recycle()
            rendered.bitmap.recycle()
        }
    }

    @Test fun originalChapterWhenExplicitlyStaged() {
        val requested=InstrumentationRegistry.getArguments().getString("crChapter")=="true"
        org.junit.Assume.assumeTrue("Original chapter not staged; no chapter result",requested)
        val file=java.io.File(target.cacheDir,"cr-issue11.cbz")
        val descriptor=instrumentation.uiAutomation.executeShellCommand("cat /data/local/tmp/cr-issue11.cbz")
        android.os.ParcelFileDescriptor.AutoCloseInputStream(descriptor).use {input ->
            file.outputStream().use {output -> input.copyTo(output)}
        }
        val engine=NeuralBalloonEngine(target)
        NeuralBalloonEngine.active.set(engine)
        val bot=AndroidComicBot(target,PackagedOpusBackend(target))
        var completed=0
        var incomplete=0
        var noText=0
        var failures=0
        try {
            Tasks.await(bot.prepareModel(false),120,TimeUnit.SECONDS)
            val ocr=EnglishPageOcr(target)
            ResilientPageTranslator(bot,ocr).use { analyzer ->
                java.util.zip.ZipFile(file).use {zip ->
                    val pages=zip.entries().asSequence().filter{!it.isDirectory &&
                        it.name.substringAfterLast('.').lowercase() in setOf("jpg","jpeg","png","webp")
                    }.sortedBy{it.name}.toList()
                    assertEquals("Original chapter page count",22,pages.size)
                    for((index,entry) in pages.withIndex()) {
                        val bitmap=zip.getInputStream(entry).use{BitmapFactory.decodeStream(it)}
                        if(bitmap==null){failures++;continue}
                        try {
                            val result=analyzer.analyze(bitmap,{false},{_,_->})
                            val picture=BubbleTextRenderer.render(bitmap,result.candidates)
                            try {
                                val residual=ocr.pageEvidence(picture.bitmap).count {r ->
                                    r.english.count {it in 'A'..'Z' || it in 'a'..'z'}>=3
                                }
                                val ok=result.detected>0 && result.detected==result.translated &&
                                    result.failed==0 && result.unassignedEnglish==0 &&
                                    picture.painted==result.translated && picture.skipped==0 && residual==0
                                if(ok)completed++ else if(result.detected==0 && residual==0 &&
                                    result.unassignedEnglish==0)noText++ else incomplete++
                                Log.i("CR-DEVICE-TEST","CHAPTER page=${index+1} detected=${result.detected} translated=${result.translated} painted=${picture.painted} failed=${result.failed} unassigned=${result.unassignedEnglish} residual=${residual} skipped=${picture.skipped}")
                            } finally {picture.bitmap.recycle()}
                        } catch(e:Exception) {
                            failures++
                            Log.e("CR-DEVICE-TEST","CHAPTER page=${index+1} failure=${e.javaClass.simpleName}")
                        } finally {bitmap.recycle()}
                    }
                }
            }
            Log.i("CR-DEVICE-TEST","CHAPTER total=22 completed=$completed incomplete=$incomplete noTextUnverified=$noText failures=$failures")
            assertEquals("No pipeline exceptions",0,failures)
            assertEquals("No incomplete detected dialogue",0,incomplete)
            assertEquals("No unverified/no-text pages",0,noText)
            assertEquals("All pages pass automated checks; manual OCR/translation review still needed",22,completed)
        } finally {
            try{bot.close()}finally{NeuralBalloonEngine.active.remove();engine.close();file.delete()}
        }
    }
}
