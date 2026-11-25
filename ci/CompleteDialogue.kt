package dev.comictranslate.cr
internal class TranslationLimitException(message:String):IllegalStateException(message)
internal object CompleteDialogue {
    fun translate(text:String,attempt:(String)->String):String {
        if(text.isBlank())return ""
        return recover(text.trim(),attempt)
    }
    private fun recover(text:String,attempt:(String)->String):String {
        try {return attempt(text)}
        catch(error:TranslationLimitException) {
            val parts=text.split(Regex("\\s+")).filter{it.isNotEmpty()}
            if(parts.size<2)throw error
            val middle=splitPoint(parts)
            val left=recover(parts.take(middle).joinToString(" "),attempt)
            val right=recover(parts.drop(middle).joinToString(" "),attempt)
            return "$left $right".trim()
        }
    }
    // Prefer a complete sentence, then a clause, only if the split remains
    // reasonably balanced. Preserve punctuation and all source words.
    internal fun splitPoint(parts:List<String>):Int {
        require(parts.size>=2)
        val middle=parts.size/2
        val low=maxOf(1,parts.size/4)
        val high=minOf(parts.size-1,parts.size-low)
        fun boundary(word:String,marks:String):Boolean {
            val end=word.trimEnd('"','\'','”','’',')',']')
            if(end.isEmpty() || end.last() !in marks)return false
            if(end.endsWith(".") && (end.matches(Regex("[A-Za-z]\\.")) ||
                end.lowercase() in setOf("mr.","mrs.","ms.","dr.","prof.","st.","vs.","etc.","e.g.","i.e.")))return false
            return true
        }
        for(marks in listOf(".!?…",";:,")) {
            val found=(low..high).filter{boundary(parts[it-1],marks)}
                .minByOrNull{kotlin.math.abs(it-middle)}
            if(found!=null)return found
        }
        return middle
    }
}
