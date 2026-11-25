package dev.comictranslate.cr
import org.junit.Test
import org.junit.Assert.*
class BalloonCandidatePolicyTest {
    @Test fun ordinaryBalloon() {
        assertTrue(BalloonCandidatePolicy.proposal(300,180,800,800,42000,false))
        assertFalse(BalloonCandidatePolicy.requiresOcr(300,180,800,800))
    }
    @Test fun wideBalloonRequiresTextEvidence() {
        assertTrue(BalloonCandidatePolicy.proposal(600,160,800,800,70000,false))
        assertTrue(BalloonCandidatePolicy.requiresOcr(600,160,800,800))
    }
    @Test fun tallBalloonRequiresTextEvidence() {
        assertTrue(BalloonCandidatePolicy.proposal(240,350,800,800,60000,false))
        assertTrue(BalloonCandidatePolicy.requiresOcr(240,350,800,800))
    }
    @Test fun backgroundAndSpecksRejected() {
        assertFalse(BalloonCandidatePolicy.proposal(800,800,800,800,640000,false))
        assertFalse(BalloonCandidatePolicy.proposal(300,180,800,800,42000,true))
        assertFalse(BalloonCandidatePolicy.proposal(6,6,800,800,36,false))
    }
}
