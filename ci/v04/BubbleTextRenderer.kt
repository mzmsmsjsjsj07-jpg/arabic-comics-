package dev.comictranslate.cr

import android.graphics.Bitmap
import android.graphics.Canvas
import android.graphics.Color
import android.graphics.Paint
import android.graphics.Rect
import android.graphics.RectF
import android.graphics.Typeface
import android.text.Layout
import android.text.StaticLayout
import android.text.TextDirectionHeuristics
import android.text.TextPaint
import dev.comictranslate.bot.android.PageCandidate
import kotlin.math.max
import kotlin.math.min

/**
 * Render each Arabic translation AT ITS OWN OCR coordinates in the comic page.
 * No translated-text panel, no joined boxes, no change to the original file.
 *
 * This is bounded local cleanup, not semantic balloon segmentation/inpainting.
 * Strongly colored/non-neutral regions get a compact rounded overlay over OCR
 * text only. It may cover artwork in difficult pages; that remains a quality
 * limitation until a real bubble mask/inpainting model is supplied.
 */
object BubbleTextRenderer {
    data class Result(val bitmap:Bitmap,val painted:Int,val skipped:Int)

    fun render(source:Bitmap, items:List<PageCandidate>):Result {
        val out=source.copy(Bitmap.Config.ARGB_8888,true)
        val canvas=Canvas(out)
        val occupied=ArrayList<Rect>()
        var drawn=0;var skipped=0
        for(item in items) {
            val text=item.translation.arabic.trim()
            if(text.isBlank() || text.none {it in '\u0600'..'\u06FF'} ||
                text.length>600 || item.bounds.width()<10 || item.bounds.height()<10) {
                skipped++;continue
            }
            val raw=item.bounds
            val dx=max(4,(raw.width()*.11f).toInt())
            val dy=max(4,(raw.height()*.13f).toInt())
            val area=Rect((raw.left-dx).coerceIn(0,source.width),
                (raw.top-dy).coerceIn(0,source.height),
                (raw.right+dx).coerceIn(0,source.width),
                (raw.bottom+dy).coerceIn(0,source.height))
            if(area.width()<28 || area.height()<20 || area.width()*area.height()>1_500_000 ||
                occupied.any { Rect.intersects(it,area) }) {skipped++;continue}
            val maxWidth=area.width()-max(6,area.width()/16)
            val maxHeight=area.height()-max(5,area.height()/12)
            val layout=fit(text,maxWidth,maxHeight)
            if(layout==null) {skipped++;continue}

            // Decide if the text is on a simple white/neutral balloon.
            val sample=IntArray(area.width()*area.height())
            source.getPixels(sample,0,area.width(),area.left,area.top,area.width(),area.height())
            val neutral=PreviewSafety.brightFraction(sample) >= .53
            val fill=if(neutral) {
                val light=sample.filter {PreviewSafety.isLightNeutral(it)}
                if(light.isNotEmpty()) {
                    Color.rgb(
                        (light.sumOf { (it ushr 16) and 255 }.toDouble()/light.size).toInt(),
                        (light.sumOf { (it ushr 8) and 255 }.toDouble()/light.size).toInt(),
                        (light.sumOf { it and 255 }.toDouble()/light.size).toInt())
                } else Color.WHITE
            } else Color.argb(242,249,249,249)

            // On neutral bubbles, clean only the old dark grayscale ink pixels.
            // Avoid the rectangle that previously spoiled bubble shapes.
            if(neutral) {
                for(i in sample.indices) {
                    val pixel=sample[i]
                    val r=(pixel ushr 16) and 255
                    val g=(pixel ushr 8) and 255
                    val b=pixel and 255
                    if(minOf(r,g,b)<215 && maxOf(r,g,b)-minOf(r,g,b)<=30)
                        sample[i]=fill
                }
                out.setPixels(sample,0,area.width(),area.left,area.top,area.width(),area.height())
            } else {
                // The fallback remains limited to this one OCR text region.
                val patch=Paint(Paint.ANTI_ALIAS_FLAG).apply {
                    color=fill;style=Paint.Style.FILL
                }
                canvas.drawRoundRect(RectF(area),5f,5f,patch)
            }
            val save=canvas.save()
            canvas.translate(area.left+(area.width()-layout.width)*.5f,
                area.top+(area.height()-layout.height)*.5f)
            layout.draw(canvas)
            canvas.restoreToCount(save)
            occupied.add(area)
            drawn++
        }
        return Result(out,drawn,skipped)
    }

    private fun fit(text:String,width:Int,height:Int):StaticLayout? {
        if(width<20 || height<16)return null
        var font=min(36f,max(11f,height*.55f))
        while(font>=8f) {
            val paint=TextPaint(Paint.ANTI_ALIAS_FLAG).apply {
                color=Color.BLACK
                textSize=font
                typeface=Typeface.create("sans-serif",Typeface.BOLD)
                isSubpixelText=true
            }
            val layout=StaticLayout.Builder.obtain(text,0,text.length,paint,width)
                .setAlignment(Layout.Alignment.ALIGN_CENTER)
                .setTextDirection(TextDirectionHeuristics.RTL)
                .setIncludePad(false)
                .build()
            if(layout.height<=height && layout.lineCount<=9)return layout
            font-=1f
        }
        return null
    }
}
