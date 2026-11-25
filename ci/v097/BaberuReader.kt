package dev.comictranslate.bot.android

import ai.onnxruntime.OnnxTensor
import ai.onnxruntime.OrtEnvironment
import ai.onnxruntime.OrtSession
import android.content.Context
import android.graphics.Bitmap
import java.io.File
import java.nio.FloatBuffer
import java.nio.LongBuffer
import org.json.JSONArray

/** Independent Android host for the Apache-2.0 Baberu ONNX graphs. */
internal class BaberuReader(private val context:Context):AutoCloseable {
    private val env=OrtEnvironment.getEnvironment()
    private val sessions=ArrayList<OrtSession>()
    private val dir=File(context.noBackupFilesDir,"baberu-v12-int4").apply {mkdirs()}
    private fun model(name:String):File {
        val target=File(dir,name)
        if(!target.isFile || target.length()<1024) {
            val temp=File(dir,name+".partial")
            context.assets.open("baberu/"+name).use {input ->
                temp.outputStream().use {input.copyTo(it)}
            }
            check(temp.renameTo(target))
        }
        return target
    }
    private fun load(name:String):OrtSession =
        OrtSession.SessionOptions().use {opt ->
            opt.setIntraOpNumThreads(2);opt.setInterOpNumThreads(1)
            env.createSession(model(name).absolutePath,opt).also {sessions.add(it)}
        }
    private val vision:OrtSession
    private val prefill:OrtSession
    private val step:OrtSession
    private val vocab:JSONArray
    init {
        try {
            vocab=JSONArray(context.assets.open("baberu/vocab.json").bufferedReader().use{it.readText()})
            vision=load("vision_int4.onnx")
            prefill=load("decoder_prefill_int8.onnx")
            step=load("decoder_step_int8.onnx")
        } catch(error:Throwable) {
            close();throw error
        }
    }
    private fun scalar(value:Long)=OnnxTensor.createTensor(env,LongBuffer.wrap(longArrayOf(value)),longArrayOf(1,1))
    private fun input(bitmap:Bitmap):OnnxTensor {
        val sized=Bitmap.createScaledBitmap(bitmap,224,224,true)
        val pixels=IntArray(224*224)
        try {sized.getPixels(pixels,0,224,0,0,224,224)}
        finally {if(sized!==bitmap)sized.recycle()}
        val n=pixels.size;val values=FloatArray(3*n)
        val mean=floatArrayOf(.485f,.456f,.406f)
        val sd=floatArrayOf(.229f,.224f,.225f)
        for(i in pixels.indices)for(c in 0..2) {
            val v=((pixels[i] shr (16-8*c)) and 255)/255f
            values[c*n+i]=(v-mean[c])/sd[c]
        }
        return OnnxTensor.createTensor(env,FloatBuffer.wrap(values),longArrayOf(1,3,224,224))
    }
    private fun pick(result:OrtSession.Result,tokens:List<Int>):Int {
        val scores=(result[0] as OnnxTensor).floatBuffer.duplicate()
        val n=vocab.length()+4
        check(scores.limit()>=n)
        val start=scores.limit()-n
        val seen=tokens.toHashSet().apply {add(1)}
        val last=tokens.lastOrNull()
        val repeats=if(last==null)0 else tokens.asReversed().takeWhile{it==last}.size
        val ch=if(last!=null && last>=4 && last-4<vocab.length())vocab.getString(last-4) else ""
        val limit=if(ch.any{it.isLetterOrDigit()})12 else 16
        var best=2;var bestScore=Float.NEGATIVE_INFINITY
        for(i in 0 until n) {
            if(i==0 || i==1 || i==3 || (i==last && repeats>=limit))continue
            var score=scores.get(start+i)
            if(i in seen)score=if(score<0)score*1.2f else score/1.2f
            if(score>bestScore){best=i;bestScore=score}
        }
        return best
    }
    @Synchronized fun read(bitmap:Bitmap):String {
        input(bitmap).use {image ->
            vision.run(mapOf("pixel_values" to image)).use {encoded ->
                val features=encoded[0] as OnnxTensor
                var pos=features.info.shape[1]+1
                var current=scalar(1).use {bos ->
                    prefill.run(mapOf("vision_embeds" to features,"input_ids" to bos))
                }
                val tokens=ArrayList<Int>()
                try {
                    repeat(256) {
                        val next=pick(current,tokens)
                        if(next==2)return tokens.joinToString(""){vocab.getString(it-4)}.trim()
                        check(next>=4 && next-4<vocab.length())
                        tokens.add(next)
                        val following=scalar(next.toLong()).use {id ->
                            scalar(pos).use {position ->
                                val feed=linkedMapOf<String,OnnxTensor>("input_ids" to id,"position_ids" to position)
                                for(i in 0 until 6) {
                                    feed["past_k"+i]=current[1+i] as OnnxTensor
                                    feed["past_v"+i]=current[7+i] as OnnxTensor
                                }
                                step.run(feed)
                            }
                        }
                        current.close()
                        current=following
                        pos++
                    }
                    throw IllegalStateException("Baberu reached the dialogue token limit")
                } finally {current.close()}
            }
        }
    }
    override fun close(){sessions.asReversed().forEach{try{it.close()}catch(_:Exception){}};sessions.clear()}
}
