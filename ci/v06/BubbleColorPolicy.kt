package dev.comictranslate.cr

/**
 * Platform-independent dominant pastel bubble background estimator.
 * Prior fixed whiteness threshold silently rejected tinted blue comic bubbles.
 */
object BubbleColorPolicy {
    data class Tone(val color:Int,val confidence:Double,val usable:Boolean)

    fun estimate(pixels:IntArray):Tone {
        if(pixels.size<64)return Tone(0,0.0,false)
        data class Sum(var count:Int=0,var r:Long=0,var g:Long=0,var b:Long=0)
        val bins=HashMap<Int,Sum>()
        var eligible=0
        for(argb in pixels) {
            val r=(argb ushr 16) and 255
            val g=(argb ushr 8) and 255
            val b=argb and 255
            val brightest=maxOf(r,g,b)
            val dullest=minOf(r,g,b)
            val brightness=(r*30+g*59+b*11)/100
            // White, cream, pale blue, pale gray; not dark artwork.
            if(brightness<157 || brightest-dullest>105)continue
            eligible++
            val key=(r/24 shl 16) or (g/24 shl 8) or (b/24)
            val bin=bins.getOrPut(key){Sum()}
            bin.count++;bin.r+=r.toLong();bin.g+=g.toLong();bin.b+=b.toLong()
        }
        val winner=bins.values.maxByOrNull {it.count}?:return Tone(0,0.0,false)
        val confidence=winner.count.toDouble()/pixels.size
        val color=(0xFF000000.toInt() or
            ((winner.r/winner.count).toInt() shl 16) or
            ((winner.g/winner.count).toInt() shl 8) or
            (winner.b/winner.count).toInt())
        return Tone(color,confidence,
            eligible.toDouble()/pixels.size>=.47 &&
            confidence>=.12 &&
            winner.count>=16)
    }

    /** Erase black/neutral letter ink when a comparable pastel background
     * has been found; keep saturated colored artwork untouched.
     */
    fun isInkPixel(pixel:Int,background:Int):Boolean {
        val r=(pixel ushr 16) and 255
        val g=(pixel ushr 8) and 255
        val b=pixel and 255
        val br=(background ushr 16) and 255
        val bg=(background ushr 8) and 255
        val bb=background and 255
        val brightness=(r*30+g*59+b*11)/100
        val backBrightness=(br*30+bg*59+bb*11)/100
        return brightness<backBrightness-38 && maxOf(r,g,b)-minOf(r,g,b)<60
    }
}
