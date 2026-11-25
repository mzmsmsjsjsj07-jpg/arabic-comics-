package dev.comictranslate.cr
import org.junit.Test
import org.junit.Assert.*
class BalloonColorPolicyTest {
    @Test fun flatColorsAndBoundaries() {
        assertTrue(BalloonColorPolicy.compatible(0xffffdf72.toInt(),0xffffd978.toInt()))
        assertTrue(BalloonColorPolicy.compatible(0xff99ddff.toInt(),0xffa0dfff.toInt()))
        assertFalse(BalloonColorPolicy.compatible(0xffffdf72.toInt(),0xffffffff.toInt()))
        assertFalse(BalloonColorPolicy.compatible(0xff99ddff.toInt(),0xff334466.toInt()))
        assertTrue(BalloonColorPolicy.luma(0xffffdf72.toInt())>155)
        assertTrue(BalloonColorPolicy.luma(0xff99ddff.toInt())>155)
    }
}
