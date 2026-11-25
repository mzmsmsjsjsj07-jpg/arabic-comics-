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
            val middle=parts.size/2
            val left=recover(parts.take(middle).joinToString(" "),attempt)
            val right=recover(parts.drop(middle).joinToString(" "),attempt)
            return "$left $right".trim()
        }
    }
}
