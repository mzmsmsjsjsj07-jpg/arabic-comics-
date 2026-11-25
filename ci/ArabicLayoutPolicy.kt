package dev.comictranslate.cr

internal object ArabicLayoutPolicy {
    fun padding(width:Int,height:Int):Int =
        (minOf(width,height)*.055f).toInt().coerceIn(1,12)
    fun score(size:Float,widths:List<Float>):Float {
        if(widths.isEmpty())return 0f
        if(widths.size==1)return size
        val max=widths.maxOrNull()?.coerceAtLeast(1f) ?: 1f
        val balance=widths.average().toFloat()/max
        val shortLast=if(widths.last()/max<.27f) .06f else 0f
        return size*(.90f+.10f*balance-shortLast)
    }
}
