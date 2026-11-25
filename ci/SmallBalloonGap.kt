package dev.comictranslate.cr

/** Conservative virtual barriers across tiny gaps between dark border segments.
 * Only bright pixels are removed from the segmentation mask, never from the image.
 * Larger openings remain unresolved. Both anchors must have directional support.
 */
internal object SmallBalloonGap {
    fun seal(classes:ByteArray,w:Int,h:Int,maxGap:Int=3):ByteArray {
        require(w>0 && h>0 && classes.size==w*h && maxGap in 1..3)
        val out=classes.copyOf()
        fun scan(length:Int,lines:Int,at:(Int,Int)->Int) {
            for(line in 0 until lines) {
                for(a in 1 until length-3) {
                    if(classes[at(a-1,line)].toInt()!=2 || classes[at(a,line)].toInt()!=2)continue
                    var end=a+1
                    while(end<length && end-a<=maxGap && classes[at(end,line)].toInt()==1)end++
                    val gap=end-a-1
                    if(gap !in 1..maxGap || end+1>=length)continue
                    if(classes[at(end,line)].toInt()!=2 || classes[at(end+1,line)].toInt()!=2)continue
                    for(k in a+1 until end)out[at(k,line)]=0
                }
            }
        }
        scan(w,h){x,y->y*w+x}
        scan(h,w){y,x->y*w+x}
        return out
    }
}
