package dev.comictranslate.cr

import android.app.Notification
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.app.Service
import android.content.Context
import android.content.Intent
import android.content.pm.ServiceInfo
import android.graphics.Bitmap
import android.os.Build
import android.os.IBinder
import com.google.android.gms.tasks.Tasks
import dev.comictranslate.bot.android.AndroidComicBot
import java.io.File
import java.util.concurrent.Executors
import java.util.concurrent.atomic.AtomicBoolean

/**
 * One explicitly started foreground operation per comic.
 *
 * - Translation remains active when the reader goes to the background
 * - Notification and reader both show page counts
 * - Results are persisted per page; retry skips successfully processed pages
 * - Force-stop/system reclaim/Android foreground-service timeouts can still
 *   interrupt the job; completed pages remain available for resuming
 */
class ComicTranslateService : Service() {
    companion object {
        const val START = "dev.comictranslate.cr.action.TRANSLATE_START"
        const val CANCEL = "dev.comictranslate.cr.action.TRANSLATE_CANCEL"
        const val PROGRESS = "dev.comictranslate.cr.action.TRANSLATE_PROGRESS"
        const val BOOK_ID = "book_id"
        private const val CHANNEL = "cr_translation"
        private const val NOTIFICATION_ID = 1904
        private const val PREFS = "cr_translation_jobs_v05"

        fun start(context:Context, bookId:String) {
            val intent=Intent(context,ComicTranslateService::class.java)
                .setAction(START).putExtra(BOOK_ID,bookId)
            if(Build.VERSION.SDK_INT>=26)context.startForegroundService(intent)
            else context.startService(intent)
        }
        fun state(context:Context, bookId:String):JobState {
            val p=context.getSharedPreferences(PREFS,Context.MODE_PRIVATE)
            val prefix=bookId+"."
            return JobState(p.getString(prefix+"state","idle")?:"idle",
                p.getInt(prefix+"current",0),
                p.getInt(prefix+"total",0),
                p.getInt(prefix+"painted",0),
                p.getInt(prefix+"errors",0),
                p.getString(prefix+"message","")?:"")
        }
        data class JobState(val state:String,val current:Int,val total:Int,
            val painted:Int,val errors:Int,val message:String)
    }

    private val cancelled=AtomicBoolean(false)
    private val active=AtomicBoolean(false)
    private val executor=Executors.newSingleThreadExecutor { task ->
        Thread(task,"cr-translate-book").apply {isDaemon=false}
    }
    private val notificationManager by lazy {
        getSystemService(Context.NOTIFICATION_SERVICE) as NotificationManager
    }
    private var bookId=""
    private lateinit var bot:AndroidComicBot
    private lateinit var analyzer:ResilientPageTranslator

    override fun onBind(intent:Intent?):IBinder?=null

    override fun onCreate() {
        super.onCreate()
        notificationManager.createNotificationChannel(NotificationChannel(
            CHANNEL,"ترجمة الكوميكس في الخلفية",NotificationManager.IMPORTANCE_LOW
        ).apply {description="تقدّم التعريب المحلي للقصص المصورة"})
    }

    override fun onStartCommand(intent:Intent?,flags:Int,startId:Int):Int {
        if(intent?.action==CANCEL) {
            cancelled.set(true)
            return START_NOT_STICKY
        }
        if(intent?.action!=START) return START_NOT_STICKY
        if(!active.compareAndSet(false,true))return START_NOT_STICKY
        bookId=intent.getStringExtra(BOOK_ID).orEmpty()
        val book=ComicLibrary.all(this).firstOrNull {it.id==bookId}
        if(book==null){active.set(false);stopSelf(startId);return START_NOT_STICKY}
        val notification=makeNotification(book.title,0,book.count,
            "يبدأ تجهيز الترجمة المحلية…",ongoing=true)
        try {
            if(Build.VERSION.SDK_INT>=35)
                startForeground(NOTIFICATION_ID,notification,
                    ServiceInfo.FOREGROUND_SERVICE_TYPE_MEDIA_PROCESSING)
            else if(Build.VERSION.SDK_INT>=29)
                startForeground(NOTIFICATION_ID,notification,
                    ServiceInfo.FOREGROUND_SERVICE_TYPE_DATA_SYNC)
            else startForeground(NOTIFICATION_ID,notification)
        } catch(error:Exception) {
            active.set(false)
            update(bookId,"failed",0,book.count,0,1,
                "تعذر إظهار إشعار الترجمة: "+error.localizedMessage)
            stopSelf(startId)
            return START_NOT_STICKY
        }
        cancelled.set(false)
        update(bookId,"working",0,book.count,0,0,"بدء الترجمة دون تنزيل نموذج")
        executor.execute {runBook(book,startId)}
        return START_NOT_STICKY
    }

    private fun runBook(book:ComicBook,startId:Int) {
        var painted=0
        var errors=0
        var processed=0
        var pagesWithoutEnglish=0
        var lastError=""
        try {
            val backend=PackagedOpusBackend(applicationContext) { message ->
                update(book.id,"working",processed,book.count,painted,errors,message)
                notifyStatus(book.title,processed,book.count,message)
            }
            bot=AndroidComicBot(applicationContext,backend)
            analyzer=ResilientPageTranslator(bot)
            update(book.id,"working",0,book.count,0,0,
                "تهيئة نموذج OPUS-MT الموجود داخل التطبيق…")
            Tasks.await(bot.prepareModel(false))
            // A successful APK build does not prove that the JNI/ONNX backend
            // works on a real Android device. Test inference before the comic.
            update(book.id,"working",0,book.count,0,0,
                "اختبار تشغيل محرك OPUS-MT على الهاتف…")
            val sample=Tasks.await(backend.translateEnglishToArabic(
                "Where did I leave my notebook?"))
            check(sample.any {it in '\u0621'..'\u064A'}) {
                "فشل الفحص الداخلي لمترجم OPUS: لم ينتج نصًا عربيًا"
            }
            for(i in 0 until book.count) {
                if(cancelled.get() || Thread.currentThread().isInterrupted)break
                val done=doneFile(book,i)
                val target=translatedFile(book,i)
                try {
                    // Do not trust stale "no-safe-bubbles" markers from v0.5!
                    // They were written even when every Arabic balloon was rejected.
                    val marker=if(done.exists())done.readText().trim() else ""
                    if(target.exists() && marker=="translated") {
                        painted++
                    } else if(marker=="no-english-v06") {
                        pagesWithoutEnglish++
                    } else {
                        if(done.exists())done.delete()
                        val src=ComicLibrary.page(applicationContext,book,i,2600)
                        try {
                            val currentPage=i+1
                            val result=analyzer.analyze(src,{cancelled.get()}) { finished,total ->
                                if(finished==1 || finished%3==0 || finished==total) {
                                    val msg="ترجمة فقاعات صفحة "+currentPage+"/"+book.count+
                                        " · "+finished+"/"+total
                                    update(book.id,"working",i,book.count,painted,errors,msg)
                                    notifyStatus(book.title,i,book.count,msg)
                                }
                            }
                            if(result.detected==0) {
                                done.writeText("no-english-v06",Charsets.UTF_8)
                                pagesWithoutEnglish++
                            } else if(result.translated==0) {
                                throw IllegalStateException(
                                    "تم العثور على "+result.detected+" نصوص، لكن لم تنجح أي ترجمة. "+
                                    (result.firstFailure?:"تحقق من محرك OPUS"))
                            } else {
                                val picture=BubbleTextRenderer.render(src,result.candidates)
                                try {
                                    if(picture.painted==0) {
                                        throw IllegalStateException("تُرجمت "+result.translated+
                                            " فقاعة، لكن لم يمكن تنظيف موضعها داخل الصورة. "+
                                            "لم تُحفظ الصفحة كأنها مترجمة.")
                                    }
                                    writePng(picture.bitmap,target)
                                    done.writeText("translated",Charsets.UTF_8)
                                    painted++
                                } finally {
                                    if(picture.bitmap!==src) picture.bitmap.recycle()
                                }
                            }
                        } finally {src.recycle()}
                    }
                } catch(error:Exception) {
                    if(cancelled.get()) break
                    errors++
                    val reason=(error.cause?.localizedMessage?:error.localizedMessage?:
                        error.javaClass.simpleName).take(230)
                    lastError="صفحة "+(i+1)+": "+reason
                    update(book.id,"working",i,book.count,painted,errors,lastError)
                    notifyStatus(book.title,i,book.count,lastError)
                }
                processed=i+1
                val message="ترجمة الصفحات "+processed+" / "+book.count+
                    " · معربة: "+painted+" · أخطاء: "+errors
                update(book.id,"working",processed,book.count,painted,errors,message)
                notifyStatus(book.title,processed,book.count,message)
            }
            val finished=!cancelled.get() && processed==book.count
            val result=when {
                !finished -> "paused"
                painted==0 && errors>0 -> "failed"
                painted==0 -> "finished"
                else -> "finished"
            }
            val message=when {
                result=="paused" -> "توقفت الترجمة؛ احتُفظ بالصفحات المعربة ويمكن استكمالها"
                painted==0 && errors>0 -> "فشل تعريب الصفحات. "+lastError+
                    " · اضغط ترجمة لإعادة المحاولة"
                painted==0 -> "لم يعثر OCR على نصوص إنجليزية قابلة للترجمة في هذه الصفحات"
                errors>0 -> "تم تعريب "+painted+" صفحة من "+book.count+
                    "، وتعذر تعريب "+errors+". "+lastError
                else -> "اكتمل تعريب "+painted+" صفحة. افتح القصة واضغط «عرض العربية»."
            }
            update(book.id,result,processed,book.count,painted,errors,message)
            notificationManager.notify(NOTIFICATION_ID,
                makeNotification(book.title,processed,book.count,message,ongoing=false))
        } catch(error:Exception) {
            val message="تعذرت الترجمة: "+(error.localizedMessage?:error.javaClass.simpleName)
            update(book.id,"failed",processed,book.count,painted,errors+1,message)
            notificationManager.notify(NOTIFICATION_ID,
                makeNotification(book.title,processed,book.count,message,ongoing=false))
        } finally {
            try {if(::analyzer.isInitialized)analyzer.close()}catch(_:Exception){}
            try {if(::bot.isInitialized)bot.close()}catch(_:Exception){}
            active.set(false)
            // Leaves the final notification visible; the running job notification
            // stays visible for the whole processing duration.
            stopForeground(STOP_FOREGROUND_DETACH)
            stopSelf(startId)
        }
    }

    private fun directory(book:ComicBook):File =
        File(filesDir,"translated_v05/"+book.id.replace(Regex("[^a-zA-Z0-9-]"),""))
            .apply {mkdirs()}
    private fun translatedFile(book:ComicBook,index:Int)=
        File(directory(book),"page-"+index+".png")
    private fun doneFile(book:ComicBook,index:Int)=
        File(directory(book),"done-"+index+".txt")

    private fun writePng(bitmap:Bitmap,target:File) {
        val tmp=File(target.parentFile,target.name+".partial")
        try {
            tmp.outputStream().use {out ->
                check(bitmap.compress(Bitmap.CompressFormat.PNG,100,out)){"فشل حفظ الصورة"}
            }
            if(target.exists())target.delete()
            check(tmp.renameTo(target)){"فشل حفظ الصفحة المعربة"}
        } finally {tmp.delete()}
    }

    private fun update(id:String,state:String,page:Int,total:Int,painted:Int,
        errors:Int,message:String) {
        val p=getSharedPreferences(PREFS,MODE_PRIVATE)
        val k=id+"."
        p.edit().putString(k+"state",state)
            .putInt(k+"current",page).putInt(k+"total",total)
            .putInt(k+"painted",painted).putInt(k+"errors",errors)
            .putString(k+"message",message).apply()
        sendBroadcast(Intent(PROGRESS).setPackage(packageName)
            .putExtra(BOOK_ID,id))
    }

    private fun notifyStatus(title:String,page:Int,total:Int,message:String) {
        notificationManager.notify(NOTIFICATION_ID,
            makeNotification(title,page,total,message,ongoing=true))
    }

    private fun makeNotification(title:String,page:Int,total:Int,message:String,
        ongoing:Boolean):Notification {
        val open=Intent(this,ComicReaderActivity::class.java)
            .putExtra(BOOK_ID,bookId)
            .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK or Intent.FLAG_ACTIVITY_SINGLE_TOP)
        val content=PendingIntent.getActivity(this,0,open,
            PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE)
        val builder=Notification.Builder(this,CHANNEL)
            .setSmallIcon(android.R.drawable.ic_menu_edit)
            .setContentTitle("CR · "+title)
            .setContentText(message)
            .setStyle(Notification.BigTextStyle().bigText(message))
            .setContentIntent(content)
            .setOngoing(ongoing)
            .setOnlyAlertOnce(true)
        if(ongoing) {
            builder.setProgress(total.coerceAtLeast(1),page.coerceAtLeast(0),false)
            val stop=PendingIntent.getService(this,1,
                Intent(this,ComicTranslateService::class.java).setAction(CANCEL),
                PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE)
            builder.addAction(android.R.drawable.ic_menu_close_clear_cancel,
                "إيقاف",stop)
        } else {
            builder.setAutoCancel(true)
            builder.setProgress(0,0,false)
        }
        return builder.build()
    }

    override fun onTaskRemoved(rootIntent:Intent?) {
        // Do not stop the foreground service when its activity is swiped away.
        super.onTaskRemoved(rootIntent)
    }

    override fun onTimeout(startId:Int,fgsType:Int) {
        cancelled.set(true)
        if(bookId.isNotBlank()) {
            val state=state(this,bookId)
            update(bookId,"paused",state.current,state.total,
                state.painted,state.errors,
                "أوقف أندرويد الترجمة الطويلة؛ المحفوظات متاحة للاستكمال")
        }
        stopSelf(startId)
    }

    override fun onDestroy() {
        cancelled.set(true)
        executor.shutdownNow()
        super.onDestroy()
    }
}
