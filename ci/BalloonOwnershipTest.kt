package dev.comictranslate.cr
import org.junit.Test
import org.junit.Assert.*
class BalloonOwnershipTest {
    @Test fun strongInteriorDespiteMissingCenter() {
        assertNotNull(BalloonOwnership.score(.80f,65,23,30))
    }
    @Test fun rejectMarginalOverlapAndExternalText() {
        assertNull(BalloonOwnership.score(.70f,70,25,50))
        assertNull(BalloonOwnership.score(.95f,46,25,40))
        assertNull(BalloonOwnership.score(.95f,60,19,40))
    }
    @Test fun rejectAmbiguity() {
        assertFalse(BalloonOwnership.unambiguous(90f,85f))
        assertTrue(BalloonOwnership.unambiguous(90f,84f))
        assertTrue(BalloonOwnership.unambiguous(90f,null))
    }
}
