package dev.comictranslate.cr
/** Single-worker, exact-input, in-memory cache; no failed or partial results. */
internal class DialogueCache(private val capacity:Int=128) {
    init {require(capacity>0)}
    private val values=LinkedHashMap<String,String>(16,.75f,true)
    fun getOrTranslate(text:String,translate:(String)->String):String {
        if(text.length>1800 || text.isBlank())return translate(text)
        values[text]?.let{return it}
        val result=translate(text)
        if(result.isNotBlank() && result.length<=3000) {
            values[text]=result
            if(values.size>capacity)values.remove(values.keys.first())
        }
        return result
    }
    fun clear()=values.clear()
}
