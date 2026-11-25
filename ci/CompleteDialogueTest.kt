package dev.comictranslate.cr
import org.junit.Test
import org.junit.Assert.*
class CompleteDialogueTest {
    @Test fun retryPreservesAllWordsAndOrder() {
        val seen=mutableListOf<String>()
        val output=CompleteDialogue.translate("one two three four five") {s ->
            if(s.split(' ').size>2)throw TranslationLimitException("limit")
            seen.add(s);s.uppercase()
        }
        assertEquals("ONE TWO THREE FOUR FIVE",output)
        assertEquals(listOf("one two","three","four five"),seen)
    }
    @Test fun shortTextRemainsWhole() {
        assertEquals("نتيجة",CompleteDialogue.translate("Hello there"){"نتيجة"})
    }
    @Test(expected=TranslationLimitException::class)
    fun indivisibleFailureIsNotSilentlyAccepted() {
        CompleteDialogue.translate("word"){throw TranslationLimitException("limit")}
    }
    @Test(expected=IllegalStateException::class)
    fun unrelatedFailureIsNotRetried() {
        CompleteDialogue.translate("one two"){error("model unavailable")}
    }

    @Test fun prefersSentenceBoundary() {
        assertEquals(3,CompleteDialogue.splitPoint("I am here. Do not leave now please".split(' ')))
    }
    @Test fun prefersClauseOverArbitraryWordSplit() {
        assertEquals(3,CompleteDialogue.splitPoint("If you can, please come home soon".split(' ')))
    }
    @Test fun abbreviationIsNotSentenceEnd() {
        assertEquals(4,CompleteDialogue.splitPoint("We met Dr. Smith at the old house".split(' ')))
    }
    @Test fun punctuationAndOrderSurviveRetry() {
        val input="I am here. Do not leave now please"
        val result=CompleteDialogue.translate(input){s->
            if(s.split(' ').size>5)throw TranslationLimitException("limit")
            s
        }
        assertEquals(input,result)
    }

}