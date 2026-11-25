package dev.comictranslate.cr
import org.junit.Test
import org.junit.Assert.*
class ArabicLayoutPolicyTest {
    @Test fun paddingAndBalancedLayout() {
        assertEquals(1,ArabicLayoutPolicy.padding(12,12))
        assertEquals(5,ArabicLayoutPolicy.padding(100,100))
        assertEquals(12,ArabicLayoutPolicy.padding(1000,1000))
        assertTrue(ArabicLayoutPolicy.score(20f,listOf(80f,75f)) >
            ArabicLayoutPolicy.score(20f,listOf(80f,10f)))
        assertEquals(20f,ArabicLayoutPolicy.score(20f,listOf(80f)),.001f)
        assertTrue(ArabicLayoutPolicy.score(30f,listOf(80f,20f)) >
            ArabicLayoutPolicy.score(20f,listOf(80f,75f)))
    }
}
