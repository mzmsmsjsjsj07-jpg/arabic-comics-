package dev.comictranslate.cr
import org.junit.Assert.*
import org.junit.Test
class HybridQualityTest {
    @Test fun acceptsArabicAndNumericOutput(){
        assertTrue(HybridQuality.acceptable("Hello","مرحباً"))
        assertTrue(HybridQuality.acceptable("123","١٢٣"))
    }
    @Test fun rejectsObviousFailures(){
        assertFalse(HybridQuality.acceptable("Hello","Hello"))
        assertFalse(HybridQuality.acceptable("Hello",""))
        assertFalse(HybridQuality.acceptable("Hello","هذا هذا هذا هذا هذا هذا"))
        assertFalse(HybridQuality.acceptable("Hello","مرحباً\uFFFD"))
    }
    @Test fun restoresSelectedPixelsOnly(){
        val bg=0xffeeeeee.toInt();val dark=0xff000000.toInt();val near=0xffe6e6e6.toInt()
        val source=IntArray(49){near};source[24]=dark;source[0]=dark
        val selected=BooleanArray(49){it==24||it==0};val safe=BooleanArray(49){it!=0}
        val out=source.copyOf();out[24]=bg
        LocalPaperRestore.restore(source,out,selected,safe,7,7,bg)
        assertEquals(near,out[24]);assertEquals(dark,out[0]);assertEquals(dark,source[24])
        assertTrue(out.indices.all{it==24||out[it]==source[it]})
        val sparse=IntArray(49){dark};val output=sparse.copyOf();output[24]=bg
        LocalPaperRestore.restore(sparse,output,selected,safe,7,7,bg)
        assertEquals(bg,output[24])
    }
}
