package dev.comictranslate.bot.android
import java.util.Locale
/** Conservative fusion: a high-confidence fragment must not erase known words. */
object OcrEvidencePolicy {
    private fun key(value:String)=Regex("[^a-z0-9]+").replace(value.lowercase(Locale.ROOT)," ").trim()
    private fun containsWords(full:String,part:String)=(" "+full+" ").contains(" "+part+" ")
    fun preferCandidate(old:String,oldConfidence:Float,candidate:String,candidateConfidence:Float):Boolean {
        val a=key(old); val b=key(candidate)
        if(b.isEmpty() || !candidateConfidence.isFinite())return false
        if(a.isEmpty() || !oldConfidence.isFinite())return true
        if(a==b)return candidateConfidence>oldConfidence+.03f
        if(containsWords(a,b))return false
        if(containsWords(b,a))return candidateConfidence>=oldConfidence-.10f
        return candidateConfidence>=oldConfidence+.12f && b.length>=a.length*.85f
    }
}
