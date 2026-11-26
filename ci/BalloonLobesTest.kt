package dev.comictranslate.cr
import org.junit.Test
import org.junit.Assert.*
class BalloonLobesTest {
    @Test fun twoConnectedLobes() {
        val w=80;val h=100
        val m=BooleanArray(w*h){i->
            val x=i%w;val y=i/w
            (x in 10..69 && (y in 8..43 || y in 56..91)) ||
                (x in 37..42 && y in 44..55)
        }
        val cut=BalloonLobes.find(m,w,h)!!
        assertFalse(cut.vertical)
        assertTrue(cut.at in 44..55)
    }
    @Test fun singleRectangleIsNotSplit() {
        assertNull(BalloonLobes.find(BooleanArray(80*50){true},80,50))
    }
    @Test fun tinyTailIsNotSplit() {
        val w=80;val h=100
        val m=BooleanArray(w*h){i-> val x=i%w;val y=i/w
            (x in 10..69 && y in 8..70)||(x in 37..42 && y in 71..95)}
        assertNull(BalloonLobes.find(m,w,h))
    }
}
