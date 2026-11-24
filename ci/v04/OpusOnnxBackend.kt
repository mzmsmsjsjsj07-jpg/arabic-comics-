package dev.comictranslate.cr

import android.content.Context
import ai.onnxruntime.OnnxTensor
import ai.onnxruntime.OrtEnvironment
import ai.onnxruntime.OrtSession
import com.google.android.gms.tasks.Task
import com.google.android.gms.tasks.Tasks
import dev.comictranslate.bot.android.NativeMarianTokenizer
import dev.comictranslate.bot.android.TranslationBackend
import org.json.JSONObject
import java.io.File
import java.net.HttpURLConnection
import java.net.URL
import java.util.concurrent.Callable
import java.util.concurrent.Executors
import java.util.concurrent.atomic.AtomicBoolean

/** OPUS-MT English -> Arabic, separate neural model and local ONNX inference.
 * Weights (~145MB) downloaded one time, no text leaves the device.
 * This changes the model but does not prove quality until real comic pages are evaluated.
 */
class OpusOnnxBackend(
    context: Context,
    private val progress: (String) -> Unit = {}
) : TranslationBackend {
    private val app = context.applicationContext
    private val home = File(app.filesDir, "models/opus-en-ar-int8-v1")
    private val work = Executors.newSingleThreadExecutor { task ->
        Thread(task,"cr-opus-translation").apply { isDaemon=true }
    }
    private val closed = AtomicBoolean()
    private val weightsUrl = "https://huggingface.co/ukrbublik/opus-mt-en-ar-int8-shift-att/resolve/3d397e6d17aa0713fa6ddb33a8bb3fbe61ac62dd/"
    private val tokensUrl = "https://huggingface.co/Helsinki-NLP/opus-mt-en-ar/resolve/03087980e8ce753d64b3248ed0a912444545b840/"
    private data class Part(val name:String,val url:String,val min:Long,val max:Long)
    private val parts = listOf(
        Part("encoder_model_quantized.onnx",weightsUrl,8_000_000L,150_000_000L),
        Part("decoder_model_quantized.onnx",weightsUrl,8_000_000L,180_000_000L),
        Part("source.spm",tokensUrl,10_000L,5_000_000L),
        Part("target.spm",tokensUrl,10_000L,5_000_000L),
        Part("vocab.json",tokensUrl,100_000L,20_000_000L)
    )
    private var environment:OrtEnvironment?=null
    private var encoder:OrtSession?=null
    private var decoder:OrtSession?=null
    private var tokenizer:NativeMarianTokenizer?=null
    @Volatile private var ready=false

    override fun prepare(wifiOnly:Boolean):Task<Void> {
        if(closed.get())return Tasks.forException(IllegalStateException("المترجم مغلق"))
        return Tasks.call(work,Callable<Void> {
            if(!ready) {
                home.mkdirs()
                parts.forEachIndexed { i,part ->
                    val file=File(home,part.name)
                    if(!file.isFile || file.length() !in part.min..part.max) {
                        progress("تحميل نموذج OPUS-MT: ملف "+(i+1)+" من "+parts.size+" (~145 MB)")
                        download(part,file)
                    }
                }
                progress("جارٍ تشغيل محرك ONNX على الهاتف…")
                val vocab=JSONObject(File(home,"vocab.json").readText(Charsets.UTF_8))
                val tok=NativeMarianTokenizer(home,vocab.getLong(">>ara<<"),
                    vocab.getLong("</s>"),vocab.getLong("<unk>"))
                try {
                    val env=OrtEnvironment.getEnvironment()
                    val options=OrtSession.SessionOptions().apply {
                        setIntraOpNumThreads(2)
                        setInterOpNumThreads(1)
                    }
                    val enc=env.createSession(File(home,"encoder_model_quantized.onnx").absolutePath,options)
                    val dec=env.createSession(File(home,"decoder_model_quantized.onnx").absolutePath,options)
                    environment=env;encoder=enc;decoder=dec;tokenizer=tok;ready=true
                } catch(error:Exception) {tok.close();throw error}
            }
            null
        })
    }

    private fun download(part:Part, destination:File) {
        val partial=File(home,part.name+".part")
        partial.delete()
        val conn=URL(part.url+part.name).openConnection() as HttpURLConnection
        conn.connectTimeout=30000;conn.readTimeout=60000
        conn.instanceFollowRedirects=true
        conn.setRequestProperty("User-Agent","CR-ComicBot/0.4")
        try {
            check(conn.responseCode in 200..299) {"تعذّر تنزيل النموذج، HTTP "+conn.responseCode}
            var count=0L
            conn.inputStream.use { input ->
                partial.outputStream().use { output ->
                    val buf=ByteArray(65536)
                    while(true) {
                        if(closed.get())throw InterruptedException("ألغي تنزيل النموذج")
                        val n=input.read(buf)
                        if(n<0)break
                        count+=n
                        check(count<=part.max){"حجم ملف نموذج غير متوقع"}
                        output.write(buf,0,n)
                    }
                }
            }
            check(count in part.min..part.max){"ملف نموذج غير مكتمل: "+part.name}
            check(partial.renameTo(destination)){"تعذر حفظ ملف النموذج"}
        } finally {conn.disconnect();partial.delete()}
    }

    override fun translateEnglishToArabic(english:String):Task<String> {
        if(closed.get())return Tasks.forException(IllegalStateException("المترجم مغلق"))
        return Tasks.call(work,Callable<String> {
            check(ready){"نموذج OPUS-MT غير جاهز"}
            if(english.isBlank())return@Callable ""
            val ids=checkNotNull(tokenizer).encodeEnglishWithArabicTargetTag(english.take(1800))
            check(ids.size in 2..256){"النص طويل جداً"}
            val env=checkNotNull(environment)
            val enc=checkNotNull(encoder)
            val dec=checkNotNull(decoder)
            OnnxTensor.createTensor(env,arrayOf(ids)).use { source ->
                OnnxTensor.createTensor(env,arrayOf(LongArray(ids.size){1L})).use { mask ->
                    enc.run(mapOf("input_ids" to source,"attention_mask" to mask)).use { encoded ->
                        @Suppress("UNCHECKED_CAST")
                        val hidden=encoded[0].value as Array<Array<FloatArray>>
                        OnnxTensor.createTensor(env,hidden).use { hiddenTensor ->
                            val generated=ArrayList<Long>()
                            val input=ArrayList<Long>();input.add(62801L)
                            for(step in 0 until 96) {
                                OnnxTensor.createTensor(env,arrayOf(input.toLongArray())).use { decIds ->
                                    val args=HashMap<String,OnnxTensor>()
                                    for(name in dec.inputNames) {
                                        val n=name.lowercase()
                                        args[name]=when {
                                            n=="input_ids" || n=="decoder_input_ids" -> decIds
                                            n.contains("encoder") && n.contains("attention_mask") -> mask
                                            n.contains("encoder") && (n.contains("hidden") || n.contains("state")) -> hiddenTensor
                                            else -> error("مدخل غير مدعوم في نموذج ONNX: "+name)
                                        }
                                    }
                                    dec.run(args).use { result ->
                                        @Suppress("UNCHECKED_CAST")
                                        val logits=result[0].value as Array<Array<FloatArray>>
                                        val values=logits[0].last()
                                        var best=0
                                        for(i in 1 until values.size)
                                            if(values[i]>values[best])best=i
                                        if(best==0) {
                                            val answer=decodeGenerated(generated)
                                            check(answer.isNotBlank()){"ترجمة فارغة"}
                                            return@Callable answer
                                        }
                                        generated.add(best.toLong())
                                        input.add(best.toLong())
                                    }
                                }
                            }
                            val answer=decodeGenerated(generated)
                            check(answer.isNotBlank()){"ترجمة فارغة"}
                            answer
                        }
                    }
                }
            }
        })
    }

    /** Some ONNX outputs include UNK or model control IDs. Previously just one
     * such ID threw and silently discarded translation of the entire page.
     */
    private fun decodeGenerated(tokens:List<Long>):String {
        val clean=tokens.filter { id ->
            id>1L && id!=4L && id!=62801L && id<62802L
        }
        check(clean.isNotEmpty()) {"لم ينتج نموذج OPUS نصًا عربيًا قابلًا للقراءة"}
        return checkNotNull(tokenizer).decodeArabic(clean.toLongArray())
    }

    override fun close() {
        if(closed.compareAndSet(false,true)) {
            work.execute {
                ready=false
                decoder?.close()
                encoder?.close()
                tokenizer?.close()
            }
            work.shutdown()
        }
    }
}
