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
                    val detector=BalloonMaskDetector(bitmap)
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
        } finally {bot.close();bitmap.recycle()}
    }
}
