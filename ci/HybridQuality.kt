package dev.comictranslate.cr

/** Reject obvious decoder failures; this is not a semantic quality metric. */
internal object HybridQuality {
    private val words=Regex("[\\p{L}\\p{N}]+")
    fun acceptable(source:String, output:String):Boolean {
        if(source.isBlank())return output.isBlank()
        if(output.isBlank() || '\uFFFD' in output)return false
        val letters=output.filter{it.isLetter()}
        if(source.any{it.isLetter()} && letters.none{Character.UnicodeScript.of(it.code)==Character.UnicodeScript.ARABIC})return false
        val tokens=words.findAll(output).map{it.value}.toList()
        if(tokens.size>=6 && tokens.windowed(5).any{it.distinct().size==1})return false
        return true
    }
}

/** Restore only pixels selected by verified glyph cleanup. Use local paper color
 * when enough nearby background samples exist; otherwise retain flat fill. */
internal object LocalPaperRestore {
    private fun channel(c:Int,shift:Int)=(c ushr shift) and 255
    private fun distance(a:Int,b:Int)=maxOf(kotlin.math.abs(channel(a,16)-channel(b,16)),kotlin.math.abs(channel(a,8)-channel(b,8)),kotlin.math.abs(channel(a,0)-channel(b,0)))
    fun restore(source:IntArray, output:IntArray, selected:BooleanArray, safe:BooleanArray, w:Int,h:Int,background:Int) {
        require(w>0 && h>0 && source.size==w*h && output.size==source.size && selected.size==source.size && safe.size==source.size)
        for(i in source.indices) {
            if(!selected[i] || !safe[i])continue
            val x=i%w; val y=i/w
            var total=0; var red=0; var green=0; var blue=0; var weightSum=0
            for(dy in -5..5)for(dx in -5..5) {
                val nx=x+dx;val ny=y+dy
                if(nx !in 0 until w || ny !in 0 until h)continue
                val j=ny*w+nx
                val c=source[j]
                if(!safe[j] || selected[j] || distance(c,background)>16)continue
                val weight=11-kotlin.math.abs(dx)-kotlin.math.abs(dy)
                red+=channel(c,16)*weight;green+=channel(c,8)*weight;blue+=channel(c,0)*weight
                weightSum+=weight;total++
            }
            if(total>=6 && weightSum>0)output[i]=(background and 0xff000000.toInt()) or ((red/weightSum) shl 16) or ((green/weightSum) shl 8) or (blue/weightSum)
        }
    }
}
