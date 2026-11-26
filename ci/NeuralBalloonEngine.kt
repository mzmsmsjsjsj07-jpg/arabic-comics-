package dev.comictranslate.cr
import android.content.Context
import android.graphics.Bitmap
import android.graphics.Canvas
import android.graphics.Color
import android.graphics.Paint
import android.graphics.Rect
import ai.onnxruntime.OnnxTensor
import ai.onnxruntime.OrtEnvironment
import ai.onnxruntime.OrtSession
import java.nio.FloatBuffer
import kotlin.math.roundToInt

/** Job-scoped neural foreground; shared between analysis and rendering. */
internal class NeuralBalloonEngine(context:Context):AutoCloseable {
    private val env=OrtEnvironment.getEnvironment()
    private val session:OrtSession
    private var last:Bitmap?=null
    private var foreground:ByteArray?=null
    init {
        val bytes=context.assets.open("bubblepop/model.onnx").use{it.readBytes()}
        OrtSession.SessionOptions().use { opts ->
            opts.setIntraOpNumThreads(2)
            opts.setInterOpNumThreads(1)
            session=env.createSession(bytes,opts)
        }
    }
    fun mask(source:Bitmap,w:Int,h:Int):ByteArray {
        if(last===source && foreground?.size==w*h)return foreground!!.copyOf()
        val mw=768;val mh=1024
        val scale=minOf(mw.toFloat()/source.width,mh.toFloat()/source.height)
        val rw=(source.width*scale).roundToInt().coerceIn(1,mw)
        val rh=(source.height*scale).roundToInt().coerceIn(1,mh)
        val x=(mw-rw)/2;val y=(mh-rh)/2
        val image=Bitmap.createBitmap(mw,mh,Bitmap.Config.ARGB_8888)
        val pixels=IntArray(mw*mh)
        try {
            val canvas=Canvas(image)
            canvas.drawColor(Color.WHITE)
            canvas.drawBitmap(source,null,Rect(x,y,x+rw,y+rh),Paint(Paint.FILTER_BITMAP_FLAG))
            image.getPixels(pixels,0,mw,0,0,mw,mh)
        } finally {image.recycle()}
        val input=FloatArray(pixels.size){i->
            val p=pixels[i]
            ((.299f*Color.red(p)+.587f*Color.green(p)+.114f*Color.blue(p))/255f-.449f)/.226f
        }
        val logits=OnnxTensor.createTensor(env,FloatBuffer.wrap(input),longArrayOf(1,1024,768,1)).use { t ->
            session.run(mapOf(session.inputNames.first() to t)).use { result ->
                val out=result[0] as OnnxTensor
                check(out.info.shape.contentEquals(longArrayOf(1,1024,768,3))) {"Unexpected BubblePop output"}
                val data=FloatArray(mw*mh*3)
                out.floatBuffer.get(data)
                data
            }
        }
        val mask=ByteArray(w*h){i->
            val mx=x+((i%w+.5)*rw/w).toInt().coerceIn(0,rw-1)
            val my=y+((i/w+.5)*rh/h).toInt().coerceIn(0,rh-1)
            val p=(my*mw+mx)*3
            // Restrict to positive foreground and confidence. No color-based expansion.
            if(logits[p]>=0f && logits[p+2]>=0f)1 else 0
        }
        last=source;foreground=mask
        return mask.copyOf()
    }
    override fun close(){last=null;foreground=null;session.close()}
    companion object {
        val active=ThreadLocal<NeuralBalloonEngine>()
    }
}
