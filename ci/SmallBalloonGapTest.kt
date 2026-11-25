package dev.comictranslate.cr
import org.junit.Test
import org.junit.Assert.*
class SmallBalloonGapTest {
    @Test fun closesOnlySmallSupportedGap() {
        val input=byteArrayOf(2,2,1,1,2,2,1,1,1,1,2,2)
        val result=SmallBalloonGap.seal(input,12,1)
        assertEquals(0,result[2].toInt())
        assertEquals(0,result[3].toInt())
        assertEquals(1,result[6].toInt())
        assertEquals(1,input[2].toInt())
        assertEquals(2,result[1].toInt())
    }
    @Test fun verticalAndUnsupportedGaps() {
        val input=byteArrayOf(2,2,1,2,2,1,2,1,1,2,1)
        val r=SmallBalloonGap.seal(input,1,input.size)
        assertEquals(0,r[2].toInt())
        assertEquals(1,r[5].toInt())
        assertEquals(1,r[7].toInt())
    }
}
