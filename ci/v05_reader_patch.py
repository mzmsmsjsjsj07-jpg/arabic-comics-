#!/usr/bin/env python3
"""Patch existing v0.4 reader: one-tap foreground translation, notification
progress, retained swipe+zoom, and no automatic translation popup."""
from pathlib import Path
import sys
root=Path(sys.argv[1]).resolve()
path=root/"app/src/main/java/dev/comictranslate/cr/ComicReaderActivity.kt"
s=path.read_text("utf8")
def once(a,b):
    global s
    if s.count(a)!=1:raise RuntimeError("Unexpected reader source: "+repr(a[:85]))
    s=s.replace(a,b)
once('view.post {askToTranslate(initial=true)}', '''refreshProgress()
        status.isClickable=true
        status.contentDescription="عرض سبب فشل الترجمة أو تقدم العمل"
        status.setOnClickListener {
            val state=ComicTranslateService.state(this,book.id)
            android.app.AlertDialog.Builder(this)
                .setTitle("تفاصيل حالة الترجمة")
                .setMessage(state.message.ifBlank{"لم تبدأ الترجمة بعد"}+
                    "\\nالصفحات: "+state.current+" / "+state.total+
                    "\\nالصفحات المعربة: "+state.painted+
                    "\\nعدد الأخطاء: "+state.errors)
                .setPositiveButton("إغلاق",null).show()
        }''')
once('"translated_v04/"','"translated_v05/"')
a=s.index("    private fun askToTranslate(initial:Boolean) {")
b=s.index("    private fun toggleArabic() {",a)
s=s[:a]+'''    /** A single tap starts the Android foreground translation service. */
    private fun startTranslation() {
        try {
            ComicTranslateService.start(this,book.id)
            processing=true
            progress.max=book.count.coerceAtLeast(1)
            progress.progress=0
            progress.visibility=View.VISIBLE
            translateButton.text="جارٍ الترجمة"
            status.text="بدأ تعريب الكوميكس. سيستمر العمل بإشعار حتى عند الخروج."
            if(android.os.Build.VERSION.SDK_INT>=33 &&
                checkSelfPermission(android.Manifest.permission.POST_NOTIFICATIONS)!=
                    android.content.pm.PackageManager.PERMISSION_GRANTED) {
                requestPermissions(arrayOf(android.Manifest.permission.POST_NOTIFICATIONS),7205)
            }
        } catch(error:Exception) {
            processing=false
            status.text="تعذر بدء الترجمة: "+(error.localizedMessage ?: "خطأ")
        }
    }

    private val jobReceiver=object:android.content.BroadcastReceiver() {
        override fun onReceive(context:android.content.Context?,intent:android.content.Intent?) {
            if(intent?.getStringExtra(ComicTranslateService.BOOK_ID)==book.id) refreshProgress()
        }
    }
    private var receiverRegistered=false

    override fun onStart() {
        super.onStart()
        val filter=android.content.IntentFilter(ComicTranslateService.PROGRESS)
        if(android.os.Build.VERSION.SDK_INT>=33)
            registerReceiver(jobReceiver,filter,android.content.Context.RECEIVER_NOT_EXPORTED)
        else registerReceiver(jobReceiver,filter)
        receiverRegistered=true
        refreshProgress()
    }

    override fun onStop() {
        if(receiverRegistered) {unregisterReceiver(jobReceiver);receiverRegistered=false}
        super.onStop()
    }

    private fun refreshProgress() {
        if(!::book.isInitialized || !::status.isInitialized)return
        val job=ComicTranslateService.state(this,book.id)
        processing=job.state=="working"
        progress.visibility=if(processing)View.VISIBLE else View.GONE
        if(processing) {
            progress.max=job.total.coerceAtLeast(1)
            progress.progress=job.current
            status.text=job.message.ifBlank{"ترجمة الصفحات: "+job.current+" / "+book.count}
        } else if(job.message.isNotBlank() && job.state in
            listOf("finished","paused","failed")) status.text=job.message
        translateButton.text=when {
            arabicVisible -> "الأصل"
            fileFor(book.lastPage).exists() -> "عرض العربية"
            processing -> "جارٍ الترجمة"
            else -> "ترجمة"
        }
    }

'''+s[b:]
once('else if(doneFor(page).exists())status.text="لم يُعثر على فقاعة قابلة للرسم بأمان في هذه الصفحة"\n            else askToTranslate(initial=false)',
     'else if(doneFor(page).exists()) { doneFor(page).delete(); startTranslation() }\n            else startTranslation()')
once('                    pageLoading=false\n                    backPage.isEnabled=index>0',
     '                    pageLoading=false\n                    refreshProgress()\n                    backPage.isEnabled=index>0')
path.write_text(s,"utf8")
print("Reader now uses background notification service; v0.4 swipe/zoom retained")
