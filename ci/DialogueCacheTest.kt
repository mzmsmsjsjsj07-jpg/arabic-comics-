package dev.comictranslate.cr
import org.junit.Test
import org.junit.Assert.*
class DialogueCacheTest {
    @Test fun exactRepeatAndEviction() {
        val c=DialogueCache(2);var calls=0
        fun get(s:String)=c.getOrTranslate(s){calls++;it.uppercase()}
        assertEquals("HELLO",get("Hello"))
        get("Go");get("Hello")
        assertEquals(2,calls)
        get("Stop");get("Go")
        assertEquals(4,calls)
        get("go")
        assertEquals(5,calls)
        c.clear();get("go")
        assertEquals(6,calls)
    }
    @Test fun failuresAndBlankResultsNotCached() {
        val c=DialogueCache();var calls=0
        try {c.getOrTranslate("x"){error("failed")}}catch(_:IllegalStateException){}
        repeat(2){c.getOrTranslate("x"){calls++;""}}
        assertEquals(2,calls)
        assertEquals("نعم",c.getOrTranslate("x"){ "نعم" })
    }
}
