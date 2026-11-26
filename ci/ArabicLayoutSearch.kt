package dev.comictranslate.cr

/** Search at half-pixel granularity for the largest layout that fits. */
internal object ArabicLayoutSearch {
    val aspects:List<Float> = listOf(0f,.45f,.65f,.85f,1f,1.2f,1.4f,1.7f,2f,2.5f,3f,4f)
    fun minSize(pageSize:Int):Float = maxOf(7f,pageSize*.0045f)
    fun maxSize(pageSize:Int,height:Int):Float = minOf(pageSize*.036f,maxOf(13f,height*.80f))
    fun <T:Any> largest(minSize:Float,maxSize:Float,fit:(Float)->T?):T? {
        val low=kotlin.math.ceil(minSize*2).toInt()
        val high=kotlin.math.floor(maxSize*2).toInt()
        if(high<low)return null
        // StaticLayout fit is approximately monotonic. Return only checked fits.
        var l=low;var r=high
        var best:T?=null
        while(l<=r) {
            val m=l+(r-l)/2
            val candidate=fit(m/2f)
            if(candidate!=null){best=candidate;l=m+1}else r=m-1
        }
        return best
    }
}
