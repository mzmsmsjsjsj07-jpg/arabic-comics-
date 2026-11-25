package dev.comictranslate.cr

/** Grow only from dark glyph pixels inside an OCR line and a verified mask. */
internal object InkCleanup {
    data class Result(val pixels:IntArray,val removed:Int,val outside:Int)
    private fun lum(c:Int)=(((c ushr 16) and 255)*30+((c ushr 8) and 255)*59+(c and 255)*11)/100
    fun clean(source:IntArray,w:Int,h:Int,safe:BooleanArray,line:BooleanArray,background:Int):Result {
        require(w>0 && h>0 && source.size==w*h && safe.size==source.size && line.size==source.size)
        val contrast=IntArray(source.size){lum(background)-lum(source[it])}
        val visited=BooleanArray(source.size)
        val queue=IntArray(source.size)
        val depth=ByteArray(source.size)
        var end=0;var start=0;var outside=0
        for(i in source.indices) {
            if(line[i] && !safe[i] && contrast[i]>=55)outside++
            if(line[i] && safe[i] && contrast[i]>=40) {visited[i]=true;queue[end++]=i}
        }
        // Recover antialiased edges up to two pixels away from glyph cores.
        while(start<end) {
            val i=queue[start++];if(depth[i]>=2)continue
            val x=i%w;val y=i/w
            for(dy in -1..1)for(dx in -1..1) {
                val nx=x+dx;val ny=y+dy
                if(nx !in 0 until w || ny !in 0 until h)continue
                val j=ny*w+nx
                if(!visited[j] && safe[j] && contrast[j]>=8) {
                    visited[j]=true;depth[j]=(depth[i]+1).toByte();queue[end++]=j
                }
            }
        }
        val output=source.copyOf()
        for(i in 0 until end)output[queue[i]]=background
        return Result(output,end,outside)
    }
}
