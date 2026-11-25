package dev.comictranslate.cr
/** OCR boxes may include padding or cross a balloon's curved corner.
 * Require strong central support, not membership of a single center pixel.
 * This only selects a candidate; actual rendering still checks the safe mask.
 */
internal object BalloonOwnership {
    fun score(overlap:Float,owned:Int,central:Int,votes:Int):Float? {
        if(overlap<.72f || owned<47 || central<20)return null
        return owned+central*.5f+votes*.35f
    }
    fun unambiguous(best:Float,second:Float?):Boolean = second==null || best-second>=6f
}
