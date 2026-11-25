package dev.comictranslate.cr
import org.junit.Test
import org.junit.Assert.*
class DarkBalloonTest {
    @Test fun reversePolarityRemovesWhiteInkOnlyInsideMask() {
        val black=0xff101010.toInt()
        val white=0xffffffff.toInt()
        val pixels=intArrayOf(white,black,white,black,white)
        val safe=booleanArrayOf(false,true,true,true,false)
        val line=booleanArrayOf(false,false,true,false,false)
        val result=InkCleanup.clean(pixels,5,1,safe,line,black)
        assertEquals(1,result.removed)
        assertEquals(black,result.pixels[2])
        assertEquals(white,result.pixels[0])
        assertEquals(white,result.pixels[4])
        assertTrue(BalloonColorPolicy.dark(black))
        assertFalse(BalloonColorPolicy.dark(white))
    }
}
