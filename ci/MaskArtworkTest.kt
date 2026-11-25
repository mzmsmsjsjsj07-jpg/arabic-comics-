package dev.comictranslate.cr
import org.junit.Test
import org.junit.Assert.*
class MaskArtworkTest {
    @Test fun preservesLargeEnclosedArtworkAndFillsSmallGlyphs() {
        val w=40; val h=40
        val m=BooleanArray(w*h){i->i%w in 2..37 && i/w in 2..37}
        for(y in 7..10)for(x in 7..9)m[y*w+x]=false
        for(y in 17..30)for(x in 17..30)m[y*w+x]=false
        val s=ClosedBalloonMask.interior(m,w,h)
        assertTrue(s[8*w+8])
        assertFalse(s[23*w+23])
        assertFalse(s[16*w+23])
        assertTrue(s[12*w+12])
        assertFalse(s[0])
        assertFalse(s[2*w+2])
        val r=ClosedBalloonMask.rectangle(s,w,h,4,4)!!
        assertTrue((r[1] until r[3]).all{y->(r[0] until r[2]).all{x->s[y*w+x]}})
    }
}
