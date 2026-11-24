package dev.comictranslate.cr

import android.graphics.Bitmap
import com.google.android.gms.tasks.Tasks
import dev.comictranslate.bot.android.AndroidComicBot
import dev.comictranslate.bot.android.EnglishPageOcr
import dev.comictranslate.bot.android.PageCandidate
import java.util.concurrent.CancellationException

/**
 * A broken OCR line or model output must NEVER discard every other bubble
 * on the same page. This class keeps per-bubble failures diagnostic and lets
 * the service save useful Arabic even when one phrase fails.
 *
 * analyze() MUST be called from a background thread.
 */
class ResilientPageTranslator(
    private val bot:AndroidComicBot,
    private val ocr:EnglishPageOcr=EnglishPageOcr()
) : AutoCloseable {
    data class Result(
        val candidates:List<PageCandidate>,
        val detected:Int,
        val translated:Int,
        val failed:Int,
        val firstFailure:String?
    )

    fun analyze(
        bitmap:Bitmap,
        cancelled:()->Boolean,
        onProgress:(Int,Int)->Unit
    ):Result {
        if(cancelled())throw CancellationException("تم إلغاء الترجمة")
        val items=Tasks.await(ocr.recognize(bitmap))
        if(items.isEmpty())return Result(emptyList(),0,0,0,null)
        val translated=ArrayList<PageCandidate>(items.size)
        var errors=0
        var firstFailure:String?=null
        items.forEachIndexed {index,item ->
            if(cancelled())throw CancellationException("تم إلغاء الترجمة")
            try {
                val result=Tasks.await(bot.translate(item.english))
                if(result.arabic.any { it in '\u0621'..'\u064A' }) {
                    translated.add(PageCandidate(item.boundingBox,result,
                        item.sourceLineCount,item.confidence,item.reviewReason))
                } else {
                    errors++
                    if(firstFailure==null)firstFailure="لم ينتج النموذج نصًا عربيًا"
                }
            } catch(error:Exception) {
                errors++
                if(firstFailure==null) {
                    val reason=error.cause?.localizedMessage?:error.localizedMessage?:
                        error.javaClass.simpleName
                    firstFailure=reason.take(280)
                }
            } finally {
                onProgress(index+1,items.size)
            }
        }
        return Result(translated,items.size,translated.size,errors,firstFailure)
    }

    override fun close()=ocr.close()
}
