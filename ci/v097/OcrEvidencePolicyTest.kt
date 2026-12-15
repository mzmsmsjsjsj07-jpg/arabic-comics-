package dev.comictranslate.cr
import dev.comictranslate.bot.android.OcrEvidencePolicy
import org.junit.Assert.*
import org.junit.Test
class OcrEvidencePolicyTest {
    private fun prefer(a:String,ac:Float,b:String,bc:Float)=OcrEvidencePolicy.preferCandidate(a,ac,b,bc)
    @Test fun fragmentCannotReplaceFullLine(){assertFalse(prefer("I am going home",.70f,"going home",.99f))}
    @Test fun fullerCorroboratedLineWins(){assertTrue(prefer("going home",.85f,"I am going home",.79f))}
    @Test fun weakExpansionRejected(){assertFalse(prefer("going home",.95f,"I am going home",.50f))}
    @Test fun lengthAloneDoesNotWin(){assertFalse(prefer("STOP NOW",.88f,"SOME OTHER WORDS",.86f))}
    @Test fun clearCorrectionWins(){assertTrue(prefer("HELL0",.60f,"HELLO",.87f))}
    @Test fun blankAndNanRejected(){assertFalse(prefer("HELLO",.6f,"",.99f));assertFalse(prefer("HELLO",.6f,"WORLD",Float.NaN))}
    @Test fun identicalReadingNeedsMeaningfulGain(){assertFalse(prefer("Hello!",.9f,"HELLO",.91f));assertTrue(prefer("Hello!",.7f,"HELLO",.9f))}
    @Test fun partialWordIsNotCorroboration(){assertFalse(prefer("HE",.88f,"THE END",.87f))}
}
