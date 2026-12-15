package dev.comictranslate.bot.android

import android.content.Context
import android.graphics.Bitmap
import android.graphics.Canvas
import android.graphics.ColorMatrix
import android.graphics.ColorMatrixColorFilter
import android.graphics.Paint
import android.graphics.Rect
import com.google.android.gms.tasks.Task
import com.google.android.gms.tasks.Tasks
import com.paddle.ocr.PaddleOCR
import com.paddle.ocr.PaddleOCRConfig
import com.paddle.ocr.EngineConfig
import kotlinx.coroutines.runBlocking
import java.util.concurrent.Callable
import java.util.concurrent.Executors
import kotlin.math.*
import org.opencv.android.OpenCVLoader

data class OcrRegion(
    val english:String,
    val boundingBox:Rect,
    val sourceLineCount:Int=1,
    val confidence:Float=.65f,
    val reviewReason:String=""
)

/** Local text geometry via PP-OCRv6; no ML Kit recognizer. */
class EnglishPageOcr(context:Context):AutoCloseable {
    private val app=context.applicationContext
    private val worker=Executors.newSingleThreadExecutor()
    private var paddle:PaddleOCR?=null
    private var baberu:BaberuReader?=null
    private var specialistDisabled=false
    @Synchronized private fun engine():PaddleOCR {
        paddle?.let {return it}
        check(OpenCVLoader.initLocal()) {"تعذر تشغيل OpenCV"}
        return runBlocking {
            PaddleOCR.create(app,PaddleOCRConfig(detLimitSideLen=1280,
                detLimitType="max",detMaxSideLimit=1920,detThresh=.22f,
                detBoxThresh=.38f,detUnclipRatio=1.35f,recScoreThresh=.22f),
                EngineConfig(numThreads=2))
        }.also {paddle=it}
    }

    @Synchronized private fun scan(bitmap:Bitmap,offsetX:Int=0,offsetY:Int=0):List<OcrRegion> {
        val result=runBlocking {engine().recognize(bitmap)}
        return result.results.mapNotNull {line ->
            val points=line.box.points
            val box=Rect(floor(points.minOf{it.x}).toInt().coerceIn(0,bitmap.width),
                floor(points.minOf{it.y}).toInt().coerceIn(0,bitmap.height),
                ceil(points.maxOf{it.x}).toInt().coerceIn(0,bitmap.width),
                ceil(points.maxOf{it.y}).toInt().coerceIn(0,bitmap.height))
            if(box.width()<3 || box.height()<3 || line.text.isBlank())return@mapNotNull null
            box.offset(offsetX,offsetY)
            OcrRegion(line.text.trim(),box,1,line.confidence)
        }
    }

    private fun overlap(a:Rect,b:Rect):Float {
        val r=Rect(a)
        if(!r.intersect(b))return 0f
        return r.width()*r.height().toFloat()/minOf(a.width()*a.height(),b.width()*b.height()).coerceAtLeast(1)
    }

    private fun mergeEvidence(all:MutableList<OcrRegion>, candidate:OcrRegion) {
        val i=all.indexOfFirst {old ->
            overlap(old.boundingBox,candidate.boundingBox)>.68f &&
                abs(old.boundingBox.centerY()-candidate.boundingBox.centerY())<=
                    minOf(old.boundingBox.height(),candidate.boundingBox.height())*.5f
        }
        if(i<0) all.add(candidate)
        else if(OcrEvidencePolicy.preferCandidate(all[i].english,all[i].confidence,
            candidate.english,candidate.confidence)) all[i]=candidate
    }

    @Synchronized fun pageEvidence(bitmap:Bitmap):List<OcrRegion> {
        val all=scan(bitmap).toMutableList()
        if(max(bitmap.width,bitmap.height)>1000) {
            val cols=if(bitmap.width>bitmap.height) 3 else 2
            val rows=if(bitmap.height>bitmap.width) 3 else 2
            val tw=ceil(bitmap.width.toDouble()/cols).toInt()
            val th=ceil(bitmap.height.toDouble()/rows).toInt()
            for(y in 0 until rows)for(x in 0 until cols) {
                val l=(x*tw-tw/7).coerceAtLeast(0)
                val t=(y*th-th/7).coerceAtLeast(0)
                val r=((x+1)*tw+tw/7).coerceAtMost(bitmap.width)
                val b=((y+1)*th+th/7).coerceAtMost(bitmap.height)
                if(r<=l || b<=t)continue
                val crop=Bitmap.createBitmap(bitmap,l,t,r-l,b-t)
                try {
                    for(candidate in scan(crop,l,t)) {
                        mergeEvidence(all,candidate)
                    }
                } finally {if(crop!==bitmap)crop.recycle()}
            }
        }
        return all
    }
    fun recognize(bitmap:Bitmap):Task<List<OcrRegion>> =
        Tasks.call(worker,Callable {pageEvidence(bitmap)})
    /** Retry weak evidence with reverse polarity on bounded crops only. */
    @Synchronized fun recognizeFocused(bitmap:Bitmap):List<OcrRegion> {
        val original=scan(bitmap)
        if(original.isNotEmpty() && original.all{it.confidence>=.75f})return original
        if(bitmap.width.toLong()*bitmap.height>2_000_000L)return original
        val inverted=try {Bitmap.createBitmap(bitmap.width,bitmap.height,Bitmap.Config.ARGB_8888)}
            catch(_:OutOfMemoryError){return original}
        try {
            val paint=Paint().apply {
                colorFilter=ColorMatrixColorFilter(ColorMatrix(floatArrayOf(
                    -1f,0f,0f,0f,255f, 0f,-1f,0f,0f,255f,
                    0f,0f,-1f,0f,255f, 0f,0f,0f,1f,0f)))
            }
            Canvas(inverted).drawBitmap(bitmap,0f,0f,paint)
            val result=original.toMutableList()
            for(candidate in scan(inverted)) {
                if(candidate.confidence>=.55f)mergeEvidence(result,candidate)
            }
            return result
        } catch(e:java.util.concurrent.CancellationException){throw e}
          catch(e:InterruptedException){throw e}
          catch(e:Exception){
            android.util.Log.w("CR-OCR","Reverse polarity fallback failed",e)
            return original
        } catch(_:OutOfMemoryError){return original}
          finally {inverted.recycle()}
    }

    /** The specialist receives only one balloon crop, never the full page. */
    @Synchronized fun readDialogue(bitmap:Bitmap):String {
        if(specialistDisabled)return ""
        val reader=try {baberu ?: BaberuReader(app).also {baberu=it}}
        catch(error:OutOfMemoryError) {specialistDisabled=true;throw error}
        return try {
            reader.read(bitmap)
        } catch (error:OutOfMemoryError) {
            // Release native sessions before the caller falls back to Paddle.
            specialistDisabled=true
            baberu=null
            reader.close()
            throw error
        }
    }

    override fun close() {
        worker.shutdown()
        synchronized(this) {
            baberu?.close();baberu=null
            paddle?.let {runBlocking {it.release()}};paddle=null
        }
    }
}
