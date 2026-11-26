package dev.comictranslate.cr
import org.junit.Test
import org.junit.Assert.*
class ArabicLayoutSearchTest {
    @Test fun largestFit() {
        var calls=0
        assertEquals(43.5f,ArabicLayoutSearch.largest(7f,100f){calls++;if(it<=43.5f)it else null}!!,0f)
        assertTrue(calls<=9)
    }
    @Test fun onlyMinimumFits(){assertEquals(7f,ArabicLayoutSearch.largest(7f,18f){if(it<=7f)it else null}!!,0f)}
    @Test fun nothingFits(){assertNull(ArabicLayoutSearch.largest<Float>(7f,18f){null})}
    @Test fun invalidRange(){assertNull(ArabicLayoutSearch.largest(10f,9f){it})}
    @Test fun allFit(){assertEquals(18f,ArabicLayoutSearch.largest(7f,18f){it}!!,0f)}
    @Test fun raisedCap(){assertTrue(ArabicLayoutSearch.maxSize(2951,100)>2951*.026f)}
    @Test fun additionalAspects(){assertEquals(12,ArabicLayoutSearch.aspects.distinct().size)}
}
