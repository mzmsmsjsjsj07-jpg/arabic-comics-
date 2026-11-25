from pathlib import Path
import sys
p=Path(sys.argv[1])/"app/src/main/java/dev/comictranslate/cr/ComicTranslateService.kt"
s=p.read_text()
def edit(old,new):
    global s
    assert s.count(old)==1,(old,s.count(old))
    s=s.replace(old,new)
edit('        private const val PREFS = "cr_translation_jobs_v05"','''        private const val PREFS = "cr_translation_jobs_v05"
        @Volatile private var runningBook:String?=null''')
edit('            return JobState(p.getString(prefix+"state","idle")?:"idle",','''            val saved=p.getString(prefix+"state","idle")?:"idle"
            val interrupted=saved=="working" && runningBook!=bookId
            return JobState(if(interrupted)"paused" else saved,''')
edit('                p.getString(prefix+"message","")?:"")','''                if(interrupted)"توقفت الترجمة السابقة؛ اضغط ترجمة لاستكمال الصفحات المتبقية"
                else p.getString(prefix+"message","")?:"")''')
edit('        cancelled.set(false)\n        update(bookId,"working"','        cancelled.set(false)\n        runningBook=bookId\n        update(bookId,"working"')
edit('                            pageDetail="صفحة "','                            if(cancelled.get() || Thread.currentThread().isInterrupted)break\n                            pageDetail="صفحة "')
edit('                                done.writeText("no-english-v0919",Charsets.UTF_8)','                                writeMarker(done,"no-english-v0919")')
edit('                                    writePng(picture.bitmap,target)','                                    if(cancelled.get() || Thread.currentThread().isInterrupted)break\n                                    writePng(picture.bitmap,target)')
edit('                                    done.writeText(if(complete)"translated-v0919" else "partial-v0919",\n                                        Charsets.UTF_8)','                                    writeMarker(done,if(complete)"translated-v0919" else "partial-v0919")')
edit('            active.set(false)\n            // Leaves','            runningBook=null\n            active.set(false)\n            // Leaves')
edit('            if(target.exists())target.delete()\n            check(tmp.renameTo(target)){"فشل حفظ الصفحة المعربة"}','            android.system.Os.rename(tmp.absolutePath,target.absolutePath)')
edit('    private fun update(id:String,state:String,page:Int,total:Int,painted:Int,','''    private fun writeMarker(target:File,marker:String) {
        val tmp=File(target.parentFile,target.name+".partial")
        try {
            tmp.outputStream().use {out ->
                out.write(marker.toByteArray(Charsets.UTF_8))
                out.fd.sync()
            }
            android.system.Os.rename(tmp.absolutePath,target.absolutePath)
        } finally {tmp.delete()}
    }

    private fun update(id:String,state:String,page:Int,total:Int,painted:Int,''')
edit('                check(bitmap.compress(Bitmap.CompressFormat.PNG,100,out)){"فشل حفظ الصورة"}','                check(bitmap.compress(Bitmap.CompressFormat.PNG,100,out)){"فشل حفظ الصورة"}\n                out.fd.sync()')
edit('        executor.shutdownNow()\n        super.onDestroy()','        executor.shutdownNow()\n        runningBook=null\n        super.onDestroy()')
p.write_text(s)
