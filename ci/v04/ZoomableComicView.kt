package dev.comictranslate.cr

import android.content.Context
import android.graphics.Bitmap
import android.graphics.Canvas
import android.graphics.Color
import android.graphics.Matrix
import android.graphics.Paint
import android.view.GestureDetector
import android.view.MotionEvent
import android.view.ScaleGestureDetector
import android.view.View
import kotlin.math.abs
import kotlin.math.max
import kotlin.math.min

/** CBZ reader viewport: pinch to zoom, double-tap 2x/fit, pan at zoom,
 * swipe left for next and right for previous page at 1x.
 * Zoom/panning cannot accidentally flip the page.
 */
class ZoomableComicView(context:Context) : View(context) {
    var onTurnPage: ((Int)->Unit)?=null
    private var bitmap:Bitmap?=null
    private val paint=Paint(Paint.FILTER_BITMAP_FLAG or Paint.ANTI_ALIAS_FLAG)
    private val transform=Matrix()
    private var fit=1f
    private var zoom=1f
    private var offsetX=0f
    private var offsetY=0f
    private var startX=0f
    private var startY=0f
    private var moving=false
    private var scaling=false
    private val minSwipe=64f*resources.displayMetrics.density

    private val pinch=ScaleGestureDetector(context,
        object:ScaleGestureDetector.SimpleOnScaleGestureListener() {
            override fun onScaleBegin(detector:ScaleGestureDetector):Boolean {scaling=true;return true}
            override fun onScale(detector:ScaleGestureDetector):Boolean {
                val source=bitmap ?:return false
                val old=fit*zoom
                val next=(zoom*detector.scaleFactor).coerceIn(1f,5f)
                val change=fit*next
                if(old<=0f)return false
                val imageX=(detector.focusX-offsetX)/old
                val imageY=(detector.focusY-offsetY)/old
                zoom=next
                offsetX=detector.focusX-imageX*change
                offsetY=detector.focusY-imageY*change
                clamp(source)
                invalidate()
                return true
            }
            override fun onScaleEnd(detector:ScaleGestureDetector) {scaling=false}
        })
    private val doubleTap=GestureDetector(context,object:GestureDetector.SimpleOnGestureListener() {
        override fun onDown(e:MotionEvent):Boolean = true
        override fun onDoubleTap(e:MotionEvent):Boolean {
            val src=bitmap ?:return false
            if(zoom>1.02f) reset(src)
            else {
                val old=fit*zoom
                zoom=2.5f
                val next=fit*zoom
                val x=(e.x-offsetX)/old
                val y=(e.y-offsetY)/old
                offsetX=e.x-x*next
                offsetY=e.y-y*next
                clamp(src)
            }
            invalidate()
            return true
        }
    })

    fun setPage(value:Bitmap?) {
        bitmap=value
        value?.let {reset(it)}
        invalidate()
    }
    fun displayedPage():Bitmap?=bitmap

    private fun reset(source:Bitmap) {
        if(width<=0||height<=0)return
        fit=min(width.toFloat()/source.width,height.toFloat()/source.height).coerceAtLeast(.001f)
        zoom=1f
        offsetX=(width-source.width*fit)/2f
        offsetY=(height-source.height*fit)/2f
    }
    private fun clamp(source:Bitmap) {
        val bw=source.width*fit*zoom
        val bh=source.height*fit*zoom
        offsetX=if(bw<=width) (width-bw)/2f else offsetX.coerceIn(width-bw,0f)
        offsetY=if(bh<=height) (height-bh)/2f else offsetY.coerceIn(height-bh,0f)
    }
    override fun onSizeChanged(w:Int,h:Int,oldw:Int,oldh:Int) {
        super.onSizeChanged(w,h,oldw,oldh)
        bitmap?.let {reset(it)}
    }
    override fun onDraw(canvas:Canvas) {
        super.onDraw(canvas)
        canvas.drawColor(Color.rgb(3,8,18))
        val src=bitmap ?:return
        transform.reset()
        transform.postScale(fit*zoom,fit*zoom)
        transform.postTranslate(offsetX,offsetY)
        canvas.drawBitmap(src,transform,paint)
    }

    override fun onTouchEvent(event:MotionEvent):Boolean {
        doubleTap.onTouchEvent(event)
        pinch.onTouchEvent(event)
        val src=bitmap ?:return true
        when(event.actionMasked) {
            MotionEvent.ACTION_DOWN -> {
                startX=event.x;startY=event.y;moving=false;scaling=false
                parent?.requestDisallowInterceptTouchEvent(true)
            }
            MotionEvent.ACTION_POINTER_DOWN -> {scaling=true;moving=true}
            MotionEvent.ACTION_MOVE -> {
                if(!pinch.isInProgress && zoom>1.01f && event.pointerCount==1) {
                    // Delta from previous touch coordinate is stored in tags.
                    val dx=event.x-(getTag(32416) as? Float ?:event.x)
                    val dy=event.y-(getTag(32417) as? Float ?:event.y)
                    offsetX+=dx;offsetY+=dy
                    clamp(src)
                    invalidate()
                }
                if(abs(event.x-startX)>12||abs(event.y-startY)>12)moving=true
            }
            MotionEvent.ACTION_UP -> {
                val dx=event.x-startX
                val dy=event.y-startY
                if(!pinch.isInProgress && !scaling && zoom<=1.01f &&
                    abs(dx)>minSwipe && abs(dx)>abs(dy)*1.4f) {
                    onTurnPage?.invoke(if(dx<0)1 else -1)
                }
                parent?.requestDisallowInterceptTouchEvent(false)
            }
            MotionEvent.ACTION_CANCEL -> parent?.requestDisallowInterceptTouchEvent(false)
        }
        if(event.actionMasked==MotionEvent.ACTION_UP||event.actionMasked==MotionEvent.ACTION_CANCEL) {
            setTag(32416,null);setTag(32417,null)
        } else if(event.pointerCount==1) {
            setTag(32416,event.x);setTag(32417,event.y)
        }
        return true
    }
}
