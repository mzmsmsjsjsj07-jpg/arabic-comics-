package dev.comictranslate.cr
internal object CaptionCandidatePolicy {
    // A clipped flat caption can be accepted only when bounded, dense and small.
    fun edgeCaption(bw:Int,bh:Int,w:Int,h:Int,area:Int,edges:Int):Boolean {
        if(w<=0 || h<=0 || bw<20 || bh<12 || edges!=1)return false
        val density=area.toDouble()/(bw.toLong()*bh)
        val fraction=area.toDouble()/(w.toLong()*h)
        return bw<=w*.75 && bh<=h*.25 && fraction<=.12 &&
            density>=.68 && bw.toDouble()/bh in 1.4..9.0
    }
}
