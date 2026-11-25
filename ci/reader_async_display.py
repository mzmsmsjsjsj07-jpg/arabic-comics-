from pathlib import Path
import sys
p=Path(sys.argv[1])/"app/src/main/java/dev/comictranslate/cr/ComicReaderActivity.kt"
s=p.read_text()
a=s.index("        val result=arabicBitmap ?: try {",s.index("    private fun toggleArabic()"))
z=s.index("\n    override fun onTrimMemory",a)
s=s[:a]+'''        if(pageLoading || arabicLoading || readerClosed.get())return
        val existing=arabicBitmap ?: arabicPageCache.get(page)
        if(existing!=null) {
            displayArabic(page,existing)
            return
        }
        val token=navToken.get()
        arabicLoading=true
        status.text="جارٍ فتح الصفحة المعربة"
        translateButton.text="جارٍ العرض"
        arabicExecutor.execute {
            val result=try {BitmapFactory.decodeFile(cached.absolutePath)}
                catch(_:Exception){null}
                catch(_:OutOfMemoryError){null}
            runOnUiThread {
                arabicLoading=false
                if(readerClosed.get() || token!=navToken.get() || page!=book.lastPage) {
                    if(!readerClosed.get())refreshProgress()
                    return@runOnUiThread
                }
                if(result==null) {
                    refreshProgress()
                    status.text="تعذر فتح الصفحة المعربة؛ حاول مجدداً"
                } else displayArabic(page,result)
            }
        }
    }

    private fun displayArabic(page:Int,result:Bitmap) {
        arabicBitmap=result
        arabicPageCache.put(page,result)
        arabicVisible=true
        preferArabic=true
        view.setPage(result)
        translateButton.text="الأصل"
        status.text=if(doneFor(page).readTextOrEmpty()=="translated-v0919")"الترجمة داخل الفقاعات · اضغط الأصل للعودة" else "ترجمة جزئية؛ اضغط مطولًا لإعادة الترجمة"
    }
''' +s[z:]
old="    private var pageLoading=false"
assert s.count(old)==1
s=s.replace(old,old+'''
    private var arabicLoading=false
    private val arabicExecutor=Executors.newSingleThreadExecutor { runnable ->
        Thread(runnable,"cr-arabic-display").apply {isDaemon=true}
    }''')
old="        cacheExecutor.shutdownNow()"
assert s.count(old)==1
s=s.replace(old,old+"\n        arabicExecutor.shutdownNow()")
p.write_text(s)
