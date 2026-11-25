from pathlib import Path
import sys
p=Path(sys.argv[1])/"app/src/main/java/dev/comictranslate/cr/ComicReaderActivity.kt"
s=p.read_text()
def edit(old,new):
    global s
    assert s.count(old)==1,(old,s.count(old))
    s=s.replace(old,new)
edit("    private val pageCache=object:LruCache<Int,Bitmap>(56*1024) {","""    private val cacheBudgetKiB=(Runtime.getRuntime().maxMemory()/1024/6)
        .coerceIn(8L*1024,96L*1024).toInt()
    private val readerClosed=AtomicBoolean(false)
    private val pageCache=object:LruCache<Int,Bitmap>(cacheBudgetKiB*7/12) {""")
edit("private val arabicPageCache=object:LruCache<Int,Bitmap>(40*1024)","private val arabicPageCache=object:LruCache<Int,Bitmap>(cacheBudgetKiB*5/12)")
edit("if(index !in 0 until book.count)return\n        cacheExecutor.execute {","""if(index !in 0 until book.count || readerClosed.get())return
        val token=navToken.get()
        cacheExecutor.execute {
            if(readerClosed.get() || token!=navToken.get())return@execute""")
edit("                pageCache.put(index,image)","                if(!readerClosed.get() && token==navToken.get())pageCache.put(index,image)")
edit("            if(fileFor(index).exists() && arabicPageCache.get(index)==null)try {","            if(!readerClosed.get() && token==navToken.get() && fileFor(index).exists() && arabicPageCache.get(index)==null)try {")
edit("BitmapFactory.decodeFile(fileFor(index).absolutePath)?.let {arabicPageCache.put(index,it)}","BitmapFactory.decodeFile(fileFor(index).absolutePath)?.let {\n                    if(!readerClosed.get() && token==navToken.get())arabicPageCache.put(index,it)\n                }")
edit("                pageCache.put(index,page)","                if(!readerClosed.get())pageCache.put(index,page)")
edit("?.also {arabicPageCache.put(index,it)}","?.also {if(!readerClosed.get())arabicPageCache.put(index,it)}")
edit("    override fun onDestroy() {\n        cacheExecutor.shutdownNow()","""    override fun onTrimMemory(level:Int) {
        super.onTrimMemory(level)
        if(level>=android.content.ComponentCallbacks2.TRIM_MEMORY_RUNNING_LOW) {
            pageCache.evictAll()
            arabicPageCache.evictAll()
        }
    }

    override fun onDestroy() {
        readerClosed.set(true)
        cacheExecutor.shutdownNow()
        pageCache.evictAll()
        arabicPageCache.evictAll()
        original=null
        arabicBitmap=null""")
p.write_text(s)
