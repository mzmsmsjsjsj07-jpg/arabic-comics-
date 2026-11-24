package dev.comictranslate.cr

import android.graphics.Bitmap
import android.graphics.Canvas
import android.graphics.Color
import android.graphics.Paint
import android.graphics.Rect
import android.graphics.Typeface
import android.text.Layout
import android.text.StaticLayout
import android.text.TextDirectionHeuristics
import android.text.TextPaint
import dev.comictranslate.bot.android.PageCandidate
import dev.comictranslate.bot.core.WarningCode
import kotlin.math.max
import kotlin.math.min

/**
 * Conservative per-balloon OCR-text replacement.
 * No combined rectangular speech bubbles and no bottom translation panel.
 * Each region is processed independently; overlapping regions are NEVER joined.
 *
 * Real image inpainting/semantic balloon segmentation is still needed to
 * accurately handle colored backgrounds and artwork behind text.
 */
object BubbleTextRenderer {
    data class Result(val bitmap:Bitmap,val painted:Int,val skipped:Int)
    private val critical=setOf(
        WarningCode.EMPTY_OUTPUT,WarningCode.NON_ARABIC_OUTPUT,
        WarningCode.UNTRANSLATED_ENGLISH,WarningCode.MISSING_NUMBERS,
        WarningCode.UNSUPPORTED_SOURCE_SCRIPT
    )

    fun render(source:Bitmap, items:List<PageCandidate>):Result {
        val out=source.copy(Bitmap.Config.ARGB_8888,true)
        val canvas=Canvas(out)
        val used=mutableListOf<Rect>()
        var painted=0;var skipped=0
        for(item in items) {
            val text=item.translation.arabic.trim()
            val raw=Rect(item.bounds)
            if(text.isBlank() || text.length>450 ||
                text.none {it in '\u0621'..'\u064A'} ||
                item.translation.warnings.any {it in critical} ||
                item.ocrReviewReason.isNotBlank() ||
                raw.width()<24 || raw.height()<10) {
                skipped++;continue
            }
            // Expand this OCR text region modestly to allow Arabic wrapping.
            // Stop expanding before reaching another text region or previously
            // written bubble; no merging of balloon groups.
            var dx=max(8,(raw.width()*.13).toInt())
            var dy=max(12,(raw.height()*.55).toInt())
            var area:Rect
            while(true) {
                area=Rect((raw.left-dx).coerceAtLeast(0),(raw.top-dy).coerceAtLeast(0),
                    (raw.right+dx).coerceAtMost(source.width),
                    (raw.bottom+dy).coerceAtMost(source.height))
                val conflict=items.any {other ->
                    other !== item && Rect.intersects(other.bounds,area)
                } || used.any {Rect.intersects(it,area)}
                if(!conflict || (dx<=2 && dy<=2))break
                dx=max(2,dx/2);dy=max(2,dy/2)
            }
            if(area.width()<40 || area.height()<28 || area.width()*area.height()>1_500_000 ||
                used.any{Rect.intersects(it,area)} ||
                items.any{it!==item && Rect.intersects(it.bounds,area)}) {
                skipped++;continue
            }
            // Use an OCR-border color sample: comic balloons can be pale BLUE,
            // cream, or gray, not just pure white. Never join adjacent bubbles.
            val pixels=IntArray(area.width()*area.height())
            source.getPixels(pixels,0,area.width(),area.left,area.top,area.width(),area.height())
            val ring=ArrayList<Int>()
            for(y in 0 until area.height()) {
                for(x in 0 until area.width()) {
                    val absoluteX=x+area.left
                    val absoluteY=y+area.top
                    if(absoluteX<raw.left || absoluteX>=raw.right ||
                        absoluteY<raw.top || absoluteY>=raw.bottom) {
                        ring.add(pixels[y*area.width()+x])
                    }
                }
            }
            val outerTone=BubbleColorPolicy.estimate(ring.toIntArray())
            val fullTone=BubbleColorPolicy.estimate(pixels)
            val tone=if(outerTone.usable)outerTone else fullTone
            if(!tone.usable) {skipped++;continue}
            val layout=fit(text,area.width()-8,area.height()-7)
            if(layout==null) {skipped++;continue}
            val background=tone.color
            // Erase dark neutral letter pixels ONLY inside the original OCR text
            // bounds. Do not erase the expanded speech balloon border.
            val erase=Rect((raw.left+1).coerceAtLeast(0),(raw.top+1).coerceAtLeast(0),
                (raw.right-1).coerceAtMost(source.width),
                (raw.bottom-1).coerceAtMost(source.height))
            if(erase.width()>0 && erase.height()>0) {
                val ink=IntArray(erase.width()*erase.height())
                source.getPixels(ink,0,erase.width(),erase.left,erase.top,erase.width(),erase.height())
                for(i in ink.indices) {
                    val pixel=ink[i]
                    val r=(pixel ushr 16) and 255
                    val g=(pixel ushr 8) and 255
                    val b=pixel and 255
                    if(BubbleColorPolicy.isInkPixel(pixel,background))
                        ink[i]=background
                }
                out.setPixels(ink,0,erase.width(),erase.left,erase.top,erase.width(),erase.height())
            }
            val state=canvas.save()
            canvas.translate(area.left+(area.width()-layout.width)*.5f,
                area.top+(area.height()-layout.height)*.5f)
            layout.draw(canvas)
            canvas.restoreToCount(state)
            used.add(area)
            painted++
        }
        return Result(out,painted,skipped)
    }

    private fun fit(text:String,width:Int,height:Int):StaticLayout? {
        if(width<32 || height<18)return null
        var font=min(33f,max(15f,height*.48f))
        while(font>=8f) {
            val paint=TextPaint(Paint.ANTI_ALIAS_FLAG).apply {
                color=Color.BLACK
                textSize=font
                typeface=Typeface.create("sans-serif",Typeface.BOLD)
            }
            val result=StaticLayout.Builder.obtain(text,0,text.length,paint,width)
                .setTextDirection(TextDirectionHeuristics.RTL)
                .setAlignment(Layout.Alignment.ALIGN_CENTER)
                .setIncludePad(false)
                .setBreakStrategy(Layout.BREAK_STRATEGY_HIGH_QUALITY)
                .build()
            if(result.height<=height && result.lineCount<=12)return result
            font-=1f
        }
        return null
    }
}
