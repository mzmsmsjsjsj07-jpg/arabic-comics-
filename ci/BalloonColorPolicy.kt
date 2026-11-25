package dev.comictranslate.cr
internal object BalloonColorPolicy {
    fun luma(c:Int)=(((c ushr 16) and 255)*30+((c ushr 8) and 255)*59+(c and 255)*11)/100
    fun compatible(a:Int,b:Int):Boolean =
        maxOf(kotlin.math.abs(((a ushr 16) and 255)-((b ushr 16) and 255)),
            kotlin.math.abs(((a ushr 8) and 255)-((b ushr 8) and 255)),
            kotlin.math.abs((a and 255)-(b and 255)))<=36
}
