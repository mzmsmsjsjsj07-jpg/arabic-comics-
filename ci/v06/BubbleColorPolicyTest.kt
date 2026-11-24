package dev.comictranslate.cr

import org.junit.Assert.*
import org.junit.Test

class BubbleColorPolicyTest {
    @Test fun recognizesPaleBlueBalloonThatV05Rejected() {
        val lightBlue=0xFFBEDDE9.toInt()
        val darkInk=0xFF191B1F.toInt()
        val pixels=IntArray(1000) { if(it%5==0)darkInk else lightBlue }
        val result=BubbleColorPolicy.estimate(pixels)
        assertTrue("Blue bubble must not be rejected as artwork",result.usable)
        assertTrue(result.confidence>=.5)
        assertTrue(BubbleColorPolicy.isInkPixel(darkInk,result.color))
        assertFalse(BubbleColorPolicy.isInkPixel(lightBlue,result.color))
    }

    @Test fun recognizesWhiteBalloon() {
        val white=0xFFF9F9F9.toInt()
        val pixels=IntArray(400) { if(it%8==0)0xFF000000.toInt() else white }
        assertTrue(BubbleColorPolicy.estimate(pixels).usable)
    }

    @Test fun rejectsDarkArtwork() {
        val pixels=IntArray(600) { if(it%2==0)0xFF27435D.toInt() else 0xFF27282F.toInt() }
        assertFalse(BubbleColorPolicy.estimate(pixels).usable)
    }

    @Test fun rejectsSaturatedArtwork() {
        val pixels=IntArray(600) { if(it%2==0)0xFFFF0030.toInt() else 0xFF0D64EF.toInt() }
        assertFalse(BubbleColorPolicy.estimate(pixels).usable)
    }

    @Test fun protectsColoredArtworkPixels() {
        val pastel=0xFFD0E8F2.toInt()
        assertFalse(BubbleColorPolicy.isInkPixel(0xFF2266DA.toInt(),pastel))
        assertTrue(BubbleColorPolicy.isInkPixel(0xFF121619.toInt(),pastel))
    }
}
