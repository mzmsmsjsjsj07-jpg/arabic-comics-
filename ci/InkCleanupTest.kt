package dev.comictranslate.cr
import org.junit.Test
import org.junit.Assert.*
class InkCleanupTest {
    @Test fun glyphEdgesAndMaskSafety() {
        val white=0xffffffff.toInt();val black=0xff000000.toInt();val gray=0xffeeeeee.toInt()
        val w=9;val h=7
        val s=IntArray(w*h){white}
        val safe=BooleanArray(w*h){it%w in 1..7 && it/w in 1..5}
        val line=BooleanArray(w*h){it%w in 2..6 && it/w in 2..4}
        s[3*w+3]=black;s[3*w+4]=gray;s[1*w+6]=gray;s[3*w]=black
        val r=InkCleanup.clean(s,w,h,safe,line,white)
        assertEquals(2,r.removed)
        assertEquals(white,r.pixels[3*w+3])
        assertEquals(white,r.pixels[3*w+4])
        assertEquals(gray,r.pixels[1*w+6])
        assertEquals(black,r.pixels[3*w])
        assertEquals(black,s[3*w+3])
        assertTrue(r.pixels.indices.all{safe[it]||r.pixels[it]==s[it]})
        val unsafe=safe.copyOf().apply{this[3*w+3]=false}
        val u=InkCleanup.clean(s,w,h,unsafe,line,white)
        assertEquals(1,u.outside)
        assertEquals(black,u.pixels[3*w+3])
        assertEquals(0,InkCleanup.clean(IntArray(w*h){white},w,h,safe,line,white).removed)
    }
    @Test fun growthIsBounded() {
        val w=10
        val white=0xffffffff.toInt();val gray=0xffdddddd.toInt()
        val pixels=IntArray(w){gray}.apply{this[0]=0xff000000.toInt()}
        val result=InkCleanup.clean(pixels,w,1,BooleanArray(w){true},BooleanArray(w){it==0},white)
        assertEquals(3,result.removed)
        assertEquals(gray,result.pixels[3])
    }
}
