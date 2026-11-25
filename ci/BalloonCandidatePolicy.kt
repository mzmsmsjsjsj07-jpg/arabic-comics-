package dev.comictranslate.cr
internal object BalloonCandidatePolicy {
    fun proposal(bw:Int,bh:Int,w:Int,h:Int,area:Int,edge:Boolean):Boolean {
        if(edge || w<=0 || h<=0 || bw<10 || bh<8 || area<45) return false
        val density=area.toDouble()/(bw.toLong()*bh)
        val fraction=area.toDouble()/(w.toLong()*h)
        return bw<=w*.95 && bh<=h*.70 && fraction<=.40 && density>=.18 && bw.toDouble()/bh in .35..9.0
    }
    fun requiresOcr(bw:Int,bh:Int,w:Int,h:Int)=bw>w*.60 || bh>h*.28
}
