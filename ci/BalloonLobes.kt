package dev.comictranslate.cr

/** Conservative projection-based separation of two lobes of one component. */
internal object BalloonLobes {
    data class Cut(val vertical:Boolean,val at:Int,val score:Float)
    fun find(mask:BooleanArray,w:Int,h:Int):Cut? {
        require(mask.size==w*h)
        if(w<24 || h<24)return null
        val rows=IntArray(h);val cols=IntArray(w)
        for(y in 0 until h)for(x in 0 until w)if(mask[y*w+x]) {
            rows[y]++;cols[x]++
        }
        fun axis(p:IntArray,vertical:Boolean):Cut? {
            val n=p.size
            val total=p.sum()
            var best:Cut?=null
            var prefix=0
            for(i in p.indices) {
                prefix+=p[i]
                if(i<n/5 || i>=n*4/5 || i<8 || n-i<8)continue
                if(prefix<total*.22 || total-prefix<total*.22)continue
                val a=p.copyOfRange(0,i).maxOrNull() ?: 0
                val b=p.copyOfRange(i+1,n).maxOrNull() ?: 0
                val peak=minOf(a,b)
                if(peak<16 || p[i]==0 || p[i]>peak*.30f)continue
                // Both sides must contain substantial interior; reject a mere tail.
                val score=1f-p[i].toFloat()/peak
                if(best==null || score>best.score)best=Cut(vertical,i,score)
            }
            return best
        }
        return listOfNotNull(axis(rows,false),axis(cols,true)).maxByOrNull{it.score}
    }
}
