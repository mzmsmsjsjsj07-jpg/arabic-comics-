package dev.comictranslate.cr
import android.graphics.Bitmap
import android.graphics.Rect

/** Independent masks: neural proposals never overwrite verified geometric interiors. */
internal class HybridBalloonDetector(source:Bitmap) {
    private val geometric=BalloonMaskDetector(source,false)
    private val neural=if(NeuralBalloonEngine.active.get()!=null)try {
        BalloonMaskDetector(source,true)
    } catch(_:Exception){null} catch(_:OutOfMemoryError){null} else null
    private val neuralBubbles=neural?.takeIf{it.usedNeuralMask}?.bubbles.orEmpty().filter {neural?.background(it)!=null}.map{it.copy(id=-it.id)}
    private val neuralIds=neuralBubbles.map{it.id}.toHashSet()
    val bubbles=neuralBubbles+geometric.bubbles.filter {g->neuralBubbles.none {n->equivalent(g.bounds,n.bounds)}}
    private fun equivalent(a:Rect,b:Rect):Boolean {
        val r=Rect(a);if(!r.intersect(b))return false
        val area=r.width().toLong()*r.height()
        return area>=.65*a.width().toLong()*a.height() && area>=.65*b.width().toLong()*b.height()
    }
    private fun raw(b:BalloonMaskDetector.Bubble)=if(b.id<0)b.copy(id=-b.id) else b
    private fun detector(b:BalloonMaskDetector.Bubble)=if(b.id<0)checkNotNull(neural) else geometric
    fun match(r:Rect):BalloonMaskDetector.Bubble? {
        neural?.match(r)?.let{it.copy(id=-it.id)}?.takeIf{it.id in neuralIds}?.let{return it}
        return geometric.match(r)
    }
    fun textLikelihood(b:BalloonMaskDetector.Bubble)=detector(b).textLikelihood(raw(b))
    fun background(b:BalloonMaskDetector.Bubble)=detector(b).background(raw(b))
    fun contains(b:BalloonMaskDetector.Bubble,x:Int,y:Int)=detector(b).contains(raw(b),x,y)
    fun textArea(b:BalloonMaskDetector.Bubble,aspect:Float=0f)=detector(b).textArea(raw(b),aspect)
}
