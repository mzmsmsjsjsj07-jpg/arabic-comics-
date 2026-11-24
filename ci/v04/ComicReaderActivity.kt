package dev.comictranslate.cr

import android.app.Activity
import android.app.AlertDialog
import android.graphics.Bitmap
import android.graphics.BitmapFactory
import android.os.Bundle
import android.view.Gravity
import android.view.View
import android.view.WindowManager
import android.widget.LinearLayout
import android.widget.ProgressBar
import android.widget.TextView
import com.google.android.gms.tasks.Tasks
import dev.comictranslate.bot.android.AndroidComicBot
import dev.comictranslate.bot.android.ComicPageAnalyzer
import java.io.File
import java.util.concurrent.atomic.AtomicBoolean
import java.util.concurrent.atomic.AtomicInteger

/** In-reader background translation of an entire comic, on-page bubble rendering,
 * no translation text panel, smooth swipe navigation and pinch-to-zoom.
 */
class ComicReaderActivity : Activity() {
    private lateinit var book:ComicBook
    private lateinit var view:ZoomableComicView
    private lateinit var info:TextView
    private lateinit var status:TextView
    private lateinit var backPage:TextView
    private lateinit var nextPage:TextView
    private lateinit var translateButton:TextView
    private lateinit var progress:ProgressBar
    private lateinit var bot:AndroidComicBot
    private lateinit var analyzer:ComicPageAnalyzer
    private var original:Bitmap?=null
    private var arabicBitmap:Bitmap?=null
    private var arabicVisible=false
    private var pageLoading=false
    private val navToken=AtomicInteger()
    private val cancelled=AtomicBoolean(false)
    private var processing=false
    private var processed=0
    private var successPages=0
    private val processLock=Any()

    private val folder:File by lazy {
        File(filesDir,"translated_v04/"+book.id.replace(Regex("[^a-zA-Z0-9-]"),"")).apply {mkdirs()}
    }
    private fun fileFor(index:Int):File = File(folder,"page-"+index+".png")
    private fun doneFor(index:Int):File = File(folder,"done-"+index+".txt")

    override fun onCreate(savedInstanceState:Bundle?) {
        super.onCreate(savedInstanceState)
        CrUi.configureWindow(this)
        val found=ComicLibrary.all(this).firstOrNull {it.id==intent.getStringExtra("book_id")}
        if(found==null){finish();return}
        book=found
        bot=AndroidComicBot(applicationContext,
            OpusOnnxBackend(applicationContext){message ->
                runOnUiThread {if(!isFinishing && !isDestroyed)status.text=message}
            })
        analyzer=ComicPageAnalyzer(bot)
        if(getSharedPreferences("cr_options",MODE_PRIVATE).getBoolean("keep_awake",false))
            window.addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON)
        build()
        showPage(book.lastPage)
        view.post {askToTranslate(initial=true)}
    }

    private fun build() {
        val layout=CrUi.vertical(this).apply{setBackgroundColor(CrUi.navy)}
        val header=CrUi.horizontal(this).apply {
            setPadding(CrUi.dp(this@ComicReaderActivity,12),CrUi.dp(this@ComicReaderActivity,8),
                CrUi.dp(this@ComicReaderActivity,12),CrUi.dp(this@ComicReaderActivity,8))
        }
        val back=CrUi.text(this,"‹",30f,true,CrUi.cyan).apply{
            gravity=Gravity.CENTER
            isClickable=true;contentDescription="إغلاق القارئ"
            setOnClickListener{finish()}
        }
        header.addView(back,LinearLayout.LayoutParams(CrUi.dp(this,46),CrUi.dp(this,48)))
        header.addView(CrUi.text(this,book.title,17f,true).apply{maxLines=1},
            LinearLayout.LayoutParams(0,-2,1f))
        translateButton=CrUi.text(this,"ترجمة",16f,true,CrUi.cyan).apply{
            gravity=Gravity.CENTER
            setPadding(CrUi.dp(this@ComicReaderActivity,13),CrUi.dp(this@ComicReaderActivity,8),
                CrUi.dp(this@ComicReaderActivity,13),CrUi.dp(this@ComicReaderActivity,8))
            background=CrUi.shape(CrUi.surface,14,ctx=this@ComicReaderActivity)
            isClickable=true;isFocusable=true
            contentDescription="عرض ترجمة هذه الصفحة داخل فقاعات الكوميكس"
            setOnClickListener{toggleArabic()}
        }
        header.addView(translateButton)
        layout.addView(header)
        progress=ProgressBar(this,null,android.R.attr.progressBarStyleHorizontal).apply {
            max=book.count
            visibility=View.GONE
            isIndeterminate=false
        }
        layout.addView(progress,LinearLayout.LayoutParams(-1,CrUi.dp(this,5)))
        view=ZoomableComicView(this).apply {
            contentDescription="صورة الكوميكس. اسحب أفقيًا لتغيير الصفحة، وكبّر بإصبعين"
            onTurnPage={delta->showPage(book.lastPage+delta)}
        }
        layout.addView(view,LinearLayout.LayoutParams(-1,0,1f))
        val footer=CrUi.horizontal(this).apply{
            setPadding(CrUi.dp(this@ComicReaderActivity,12),CrUi.dp(this@ComicReaderActivity,5),
                CrUi.dp(this@ComicReaderActivity,12),CrUi.dp(this@ComicReaderActivity,5))
        }
        backPage=CrUi.text(this,"السابق",15f,true).apply{
            gravity=Gravity.CENTER;isClickable=true
            background=CrUi.shape(CrUi.surface,14,ctx=this@ComicReaderActivity)
            setOnClickListener{showPage(book.lastPage-1)}
        }
        footer.addView(backPage,LinearLayout.LayoutParams(0,CrUi.dp(this,48),1f))
        info=CrUi.text(this,"",14f,true,CrUi.cyan).apply{gravity=Gravity.CENTER}
        footer.addView(info,LinearLayout.LayoutParams(0,CrUi.dp(this,48),1f))
        nextPage=CrUi.text(this,"التالي",15f,true).apply{
            gravity=Gravity.CENTER;isClickable=true
            background=CrUi.shape(CrUi.raised,14,ctx=this@ComicReaderActivity)
            setOnClickListener{showPage(book.lastPage+1)}
        }
        footer.addView(nextPage,LinearLayout.LayoutParams(0,CrUi.dp(this,48),1f))
        layout.addView(footer)
        status=CrUi.text(this,"اسحب للتنقل · اضغط مرتين للتكبير",12f,false,CrUi.muted).apply{
            gravity=Gravity.CENTER;maxLines=2
        }
        layout.addView(status,LinearLayout.LayoutParams(-1,CrUi.dp(this,41)))
        setContentView(layout)
        CrUi.applyInsets(layout)
    }

    private fun showPage(index:Int) {
        if(pageLoading || index !in 0 until book.count)return
        pageLoading=true
        val token=navToken.incrementAndGet()
        info.text=(index+1).toString()+" / "+book.count
        status.text="جارٍ فتح الصفحة…"
        backPage.isEnabled=false;nextPage.isEnabled=false
        Thread {
            try {
                val page=ComicLibrary.page(applicationContext,book,index,3000)
                runOnUiThread {
                    if(token!=navToken.get()||isFinishing||isDestroyed)return@runOnUiThread
                    original=page;arabicBitmap=null;arabicVisible=false
                    view.setPage(page)
                    book.lastPage=index;book.lastReadAt=System.currentTimeMillis()
                    val books=ComicLibrary.all(this)
                    books.firstOrNull {it.id==book.id}?.apply {
                        lastPage=index;lastReadAt=book.lastReadAt
                    }
                    ComicLibrary.store(this,books)
                    translateButton.text="ترجمة"
                    status.text=if(fileFor(index).exists())"الصفحة معربة وجاهزة؛ اضغط ترجمة"
                    else if(processing)"تجري ترجمة القصة في الخلفية…"
                    else "اسحب للتنقل · كبّر بإصبعين · اضغط ترجمة"
                    pageLoading=false
                    backPage.isEnabled=index>0
                    nextPage.isEnabled=index<book.count-1
                }
            } catch(error:Exception) {
                runOnUiThread {
                    if(token==navToken.get()&&!isFinishing) {
                        status.text="تعذر فتح الصفحة: "+error.localizedMessage
                        pageLoading=false
                        backPage.isEnabled=index>0;nextPage.isEnabled=index<book.count-1
                    }
                }
            }
        }.start()
    }

    private fun askToTranslate(initial:Boolean) {
        if(isFinishing || isDestroyed || processing)return
        if(initial) {
            if(getSharedPreferences("cr_prompt",MODE_PRIVATE).getBoolean(book.id,false))return
            getSharedPreferences("cr_prompt",MODE_PRIVATE).edit().putBoolean(book.id,true).apply()
            if(book.count>0 && (0 until book.count).all {doneFor(it).exists()})return
        }
        AlertDialog.Builder(this)
            .setTitle("هل تريد ترجمة هذا الكوميكس؟")
            .setMessage("سيُنزَّل نموذج OPUS-MT المستقل أول مرة (نحو 145MB)، ثم يتعرف ComicBot على الفقاعات ويعرب صفحات القصة محليًا. سيظهر شريط تقدم، وبعد الانتهاء اضغط «ترجمة» لعرض العربية داخل الصفحة. الصورة الأصلية لن تتغير. قد يستغرق الأمر وقتًا مع القصص الطويلة.")
            .setPositiveButton("نعم، ابدأ الترجمة") {_,_->pretranslate()}
            .setNegativeButton("لا، قراءة الأصلية",null)
            .show()
    }

    private fun pretranslate() {
        if(processing)return
        processing=true
        cancelled.set(false)
        progress.max=book.count
        progress.progress=0
        progress.visibility=View.VISIBLE
        status.text="تجهيز نموذج OPUS-MT الإنجليزي العربي…"
        bot.prepareModel(wifiOnly=false).addOnCompleteListener {task ->
            if(isDestroyed || isFinishing || cancelled.get())return@addOnCompleteListener
            if(!task.isSuccessful) {
                processing=false
                progress.visibility=View.GONE
                status.text="تعذر تجهيز OPUS-MT: "+(task.exception?.localizedMessage?:"تأكد من وجود مساحة وإنترنت")
                AlertDialog.Builder(this).setTitle("تعذر بدء الترجمة")
                    .setMessage(task.exception?.localizedMessage?:"فشل تحميل أو تشغيل النموذج. جرّب لاحقًا.")
                    .setPositiveButton("حسنًا",null).show()
                return@addOnCompleteListener
            }
            status.text="جارٍ ترجمة صفحات الكوميكس…"
            Thread {
                var translated=0
                var problems=0
                for(i in 0 until book.count) {
                    if(cancelled.get() || isDestroyed)break
                    try {
                        if(!doneFor(i).exists()) {
                            val src=ComicLibrary.page(applicationContext,book,i,2400)
                            val candidates=Tasks.await(analyzer.analyze(src))
                            if(candidates.isNotEmpty()) {
                                val picture=BubbleTextRenderer.render(src,candidates)
                                if(picture.painted>0) {
                                    val target=fileFor(i)
                                    val temporary=File(folder,"page-"+i+".tmp")
                                    temporary.outputStream().use { output ->
                                        check(picture.bitmap.compress(Bitmap.CompressFormat.PNG,100,output))
                                    }
                                    check(temporary.renameTo(target)){"تعذر تخزين الصفحة المعربة"}
                                    translated++
                                    if(picture.bitmap!==src)picture.bitmap.recycle()
                                }
                            }
                            doneFor(i).writeText("processed-v04",Charsets.UTF_8)
                            src.recycle()
                        } else if(fileFor(i).exists()) translated++
                    } catch(error:Exception) {
                        problems++
                    }
                    val current=i+1
                    runOnUiThread {
                        if(!isDestroyed && !isFinishing) {
                            progress.progress=current
                            status.text="ترجمة الصفحات: "+current+" / "+book.count+
                                " · "+(current*100/book.count)+"%"
                        }
                    }
                }
                val got=translated;val failed=problems
                runOnUiThread {
                    if(isDestroyed || isFinishing)return@runOnUiThread
                    processing=false
                    progress.visibility=View.GONE
                    status.text=if(cancelled.get())"أوقفت الترجمة؛ يمكنك إعادة المحاولة"
                        else "انتهى تجهيز "+got+" صفحة معربة. اضغط «ترجمة» لعرضها. أخطاء: "+failed
                }
            }.start()
        }
    }

    private fun toggleArabic() {
        val source=original ?:return
        if(arabicVisible) {
            arabicVisible=false;view.setPage(source);translateButton.text="ترجمة"
            status.text="عرض الصفحة الأصلية"
            return
        }
        val page=book.lastPage
        val cached=fileFor(page)
        if(!cached.exists()) {
            if(processing)status.text="هذه الصفحة لم تنته ترجمتها؛ يظهر شريط التقدم أعلاه"
            else if(doneFor(page).exists())status.text="لم يُعثر على فقاعة قابلة للرسم بأمان في هذه الصفحة"
            else askToTranslate(initial=false)
            return
        }
        val result=arabicBitmap ?: try {
            BitmapFactory.decodeFile(cached.absolutePath)
        } catch(_:Exception){null}
        if(result==null) {
            status.text="تعذر فتح الصفحة المعربة؛ أعد ترجمة القصة"
            cached.delete();doneFor(page).delete()
            return
        }
        arabicBitmap=result
        arabicVisible=true
        view.setPage(result)
        translateButton.text="الأصل"
        status.text="الترجمة داخل الفقاعات · اضغط الأصل للعودة"
    }

    override fun onDestroy() {
        cancelled.set(true)
        navToken.incrementAndGet()
        if(::analyzer.isInitialized)analyzer.close()
        if(::bot.isInitialized)bot.close()
        super.onDestroy()
    }
}
