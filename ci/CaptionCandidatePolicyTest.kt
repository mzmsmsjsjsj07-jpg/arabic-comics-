package dev.comictranslate.cr
import org.junit.Test
import org.junit.Assert.*
class CaptionCandidatePolicyTest {
    @Test fun boundedCaptionAndRejectPageBackground() {
        assertTrue(CaptionCandidatePolicy.edgeCaption(320,90,800,800,25000,1))
        assertFalse(CaptionCandidatePolicy.edgeCaption(800,800,800,800,640000,4))
        assertFalse(CaptionCandidatePolicy.edgeCaption(320,90,800,800,25000,2))
        assertFalse(CaptionCandidatePolicy.edgeCaption(320,90,800,800,8000,1))
        assertFalse(CaptionCandidatePolicy.edgeCaption(320,240,800,800,70000,1))
        assertFalse(CaptionCandidatePolicy.edgeCaption(80,100,800,800,7500,1))
    }
}
