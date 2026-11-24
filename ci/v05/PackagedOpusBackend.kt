package dev.comictranslate.cr

import android.content.Context
import com.google.android.gms.tasks.Task
import com.google.android.gms.tasks.Tasks
import dev.comictranslate.bot.android.TranslationBackend
import java.io.File
import java.security.MessageDigest
import java.util.concurrent.Callable
import java.util.concurrent.Executors

/**
 * Entire OPUS-MT en->ar model is bundled in APK assets and is copied privately
 * on first run. No model is downloaded from the internet by the end user.
 * All assets have SHA-256 hashes generated at build time.
 */
class PackagedOpusBackend(
    context: Context,
    private val onStatus: (String) -> Unit = {}
) : TranslationBackend {
    private val app = context.applicationContext
    private val delegate = OpusOnnxBackend(app, onStatus)
    private val executor = Executors.newSingleThreadExecutor { r ->
        Thread(r,"cr-install-bundled-model").apply {isDaemon=true}
    }
    private val directory = File(app.filesDir,"models/opus-en-ar-int8-v1")
    private var closed=false

    override fun prepare(wifiOnly:Boolean):Task<Void> {
        if(closed) return Tasks.forException(IllegalStateException("المحرك مغلق"))
        return Tasks.call(executor, Callable<Void> {
            val manifest=app.assets.open("opus/checksums.txt").bufferedReader(Charsets.UTF_8).use { reader ->
                reader.lineSequence().filter {it.isNotBlank()}.map {line ->
                    val parts=line.trim().split(Regex("\\s+"), limit=2)
                    require(parts.size==2 && parts[1].matches(Regex("[a-zA-Z0-9_.-]+"))) {
                        "قائمة ملفات OPUS غير صالحة"
                    }
                    parts[1] to parts[0].lowercase()
                }.toMap()
            }
            check(manifest.keys.containsAll(listOf(
                "encoder_model_quantized.onnx","decoder_model_quantized.onnx",
                "source.spm","target.spm","vocab.json"))) {
                "ملفات الترجمة غير مكتملة داخل APK"
            }
            directory.mkdirs()
            manifest.entries.forEachIndexed {index, (name,expected) ->
                if(closed) throw InterruptedException("تم إيقاف المحرك")
                val file=File(directory,name)
                if(!file.isFile || sha256(file)!=expected) {
                    onStatus("تهيئة نموذج الترجمة المضمّن: "+(index+1)+" / "+manifest.size)
                    val tmp=File(directory,name+".installing")
                    tmp.delete()
                    try {
                        app.assets.open("opus/"+name).use {source ->
                            tmp.outputStream().use {target -> source.copyTo(target,64*1024)}
                        }
                        check(sha256(tmp)==expected){"ملف ترجمة غير مكتمل: "+name}
                        if(file.exists()) check(file.delete()){"تعذر استبدال ملف النموذج"}
                        check(tmp.renameTo(file)){"تعذر تثبيت نموذج الترجمة"}
                    } finally {tmp.delete()}
                }
            }
            // The underlying model's fetch path is never used: all five files
            // exist and pass SHA-256 verification before delegate.prepare().
            Tasks.await(delegate.prepare(false))
            null
        })
    }

    private fun sha256(file:File):String {
        val digest=MessageDigest.getInstance("SHA-256")
        file.inputStream().use {stream ->
            val buf=ByteArray(65536)
            while(true) {
                val n=stream.read(buf)
                if(n<0)break
                digest.update(buf,0,n)
            }
        }
        return digest.digest().joinToString("") {"%02x".format(it)}
    }

    override fun translateEnglishToArabic(english:String):Task<String> =
        delegate.translateEnglishToArabic(english)

    override fun close() {
        closed=true
        executor.shutdownNow()
        delegate.close()
    }
}
