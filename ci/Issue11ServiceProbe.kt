package dev.comictranslate.cr

import android.content.Context
import android.content.Intent
import android.net.Uri
import android.os.ParcelFileDescriptor
import android.os.SystemClock
import android.util.Log
import androidx.test.ext.junit.runners.AndroidJUnit4
import androidx.test.platform.app.InstrumentationRegistry
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test
import org.junit.runner.RunWith
import java.io.File

@RunWith(AndroidJUnit4::class)
class Issue11ServiceProbe {
    @Test fun processesTheOriginalChapterThroughTheAppService() {
        val instrumentation=InstrumentationRegistry.getInstrumentation()
        org.junit.Assume.assumeTrue("The chapter must be explicitly staged",
            InstrumentationRegistry.getArguments().getString("crChapter")=="true")
        val context=instrumentation.targetContext
        val archiveFile=File(context.cacheDir,"service-issue11.cbz")
        ParcelFileDescriptor.AutoCloseInputStream(instrumentation.uiAutomation
            .executeShellCommand("cat /data/local/tmp/cr-issue11.cbz")).use {input ->
            archiveFile.outputStream().use(input::copyTo)
        }
        val pages=archiveFile.inputStream().use(ComicZip::index)
        assertEquals(22,pages.size)
        val book=ComicBook("issue11-"+java.util.UUID.randomUUID(),"Issue #11",Uri.fromFile(archiveFile).toString(),true,pages)
        Log.i("CR-ISSUE11","Starting clean chapter run id=${book.id}")
        ComicLibrary.store(context,mutableListOf(book))
        context.getSharedPreferences("cr_library",Context.MODE_PRIVATE).edit().commit()
        context.startActivity(Intent(context,HomeActivity::class.java).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK))
        SystemClock.sleep(1800)
        ComicTranslateService.start(context,book.id)
        val deadline=SystemClock.elapsedRealtime()+40*60_000L
        var last=""
        var state=ComicTranslateService.state(context,book.id)
        while(SystemClock.elapsedRealtime()<deadline) {
            state=ComicTranslateService.state(context,book.id)
            val summary="${state.state} ${state.current}/${state.total} painted=${state.painted} errors=${state.errors} ${state.message}"
            if(summary!=last){Log.i("CR-ISSUE11",summary);last=summary}
            if(state.state in setOf("finished","partial","failed","paused"))break
            SystemClock.sleep(500)
        }
        for(index in pages.indices) {
            val details=ComicTranslateService.pageDetails(context,book.id,index)
            val failure=ComicTranslateService.pageFailure(context,book.id,index)
            Log.i("CR-ISSUE11","page=${index+1} | ${details.orEmpty()} | ${failure.orEmpty()}")
        }
        assertEquals("All original pages must reach a result",22,state.current)
        assertTrue(state.message,state.state in setOf("finished","partial"))
    }
}
