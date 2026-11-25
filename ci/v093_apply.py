from pathlib import Path
import sys,re
root=Path(sys.argv[1])
app=root/"app/src/main/java/dev/comictranslate/cr"
bot=root/"comicbot/src/main/java/dev/comictranslate/bot/android"
def edit(path,pairs):
    s=path.read_text()
    for old,new in pairs:
        assert s.count(old)==1, (str(path),old[:110],s.count(old))
        s=s.replace(old,new)
    path.write_text(s)

# Focused passes bypass page-level fusion: compare independent readings before
# the page-level disagreement flag can suppress a complete balloon.
edit(bot/"EnglishPageOcr.kt",[
("    private fun compact(s:String)", """    /** Raw line OCR for a balloon crop, on the calling background worker.
     * The crop is already upscaled; do not tile it or merge neighboring lines. */
    fun recognizeFocused(bitmap:Bitmap):List<OcrRegion> {
        val text=Tasks.await(recognizer.process(InputImage.fromBitmap(bitmap,0)))
        return toReadings(text,1f,.82f).map {candidate ->
            OcrRegion(candidate.text,Rect(candidate.box.left.coerceIn(0,bitmap.width),
                candidate.box.top.coerceIn(0,bitmap.height),
                candidate.box.right.coerceIn(0,bitmap.width),
                candidate.box.bottom.coerceIn(0,bitmap.height)),1,candidate.confidence)
        }.filter {it.boundingBox.width()>2 && it.boundingBox.height()>2}
    }

    private fun compact(s:String)""")])
# Pure Kotlin consensus: select independent agreement, never append conflicting
# variants of the same physical line to the dialogue.
(app/"BalloonOcrConsensus.kt").write_text("""package dev.comictranslate.cr

import java.util.Locale

internal object BalloonOcrConsensus {
    data class Reading(val text:String,val pass:Int,val flagged:Boolean)
    data class Choice(val index:Int,val unresolved:Boolean)
    private fun key(s:String)=s.lowercase(Locale.ROOT).filter {it.isLetterOrDigit()}
    fun choose(readings:List<Reading>):Choice {
        require(readings.isNotEmpty())
        val entries=readings.indices.filter {key(readings[it].text).isNotEmpty()}
        if(entries.isEmpty())return Choice(0,true)
        val votes=entries.groupBy {key(readings[it].text)}
        val agreed=votes.values.filter {group ->
            group.map {readings[it].pass}.distinct().size>=2 &&
            group.any {readings[it].pass>0 && !readings[it].flagged}
        }
        val best=agreed.maxWithOrNull(compareBy<List<Int>> {
            it.map {i->readings[i].pass}.distinct().size
        }.thenBy {key(readings[it.first()].text).length})
        if(best!=null) {
            val value=key(readings[best.first()].text)
            // If two independent readings support a competing spelling, require review.
            val competing=agreed.any {g -> g!==best && key(readings[g.first()].text)!=value}
            // Do not silently choose a truncated fragment over a longer variant.
            val truncated=entries.any {i ->
                val k=key(readings[i].text)
                k.length>value.length && k.contains(value)
            }
            return Choice(best.maxByOrNull {readings[it].text.length}!!,competing||truncated)
        }
        val selected=entries.maxWithOrNull(compareBy<Int> {
            if(readings[it].flagged)0 else 1
        }.thenBy {key(readings[it].text).length})!!
        val chosen=key(readings[selected].text)
        val conflict=entries.any {i ->
            val k=key(readings[i].text)
            k!=chosen && !chosen.contains(k)
        }
        return Choice(selected,readings[selected].flagged || conflict)
    }
}
""")
# OCR ownership: evaluate actual enclosed pixels, not just the rectangle or
# a majority of bright pixels from a neighboring component.
edit(app/"BalloonMaskDetector.kt",[
("private val masks=HashMap<Int,Mask>()","private val masks=HashMap<Int,Mask>()\n    private val byId:Map<Int,Bubble>"),
("}.sortedWith(compareBy<Bubble> {it.bounds.top}.thenBy {it.bounds.left})","}.sortedWith(compareBy<Bubble> {it.bounds.top}.thenBy {it.bounds.left})\n        byId=bubbles.associateBy {it.id}"),
("val best=votes.filterKeys { id -> bubbles.any {it.id==id} }.maxByOrNull {it.value} ?: return null\n        if(best.value<max(12,samples/5))return null\n        val bubble=bubbles.firstOrNull {it.id==best.key}?:return null","""val ranked=votes.entries.filter {it.key in byId}.sortedByDescending {it.value}
        for(candidate in ranked.take(4)) {
            val bubble=byId[candidate.key] ?:continue
            if(candidate.value<5)continue
            if(ownsLine(bubble,r))return bubble
        }
        // Dense bold letters sometimes occupy almost all sampled points.
        // Try nearby closed interiors, not an arbitrary rectangle.
        val nearby=bubbles.filter {it.bounds.contains(r.centerX(),r.centerY())}
            .sortedBy {it.bounds.width().toLong()*it.bounds.height()}
        return nearby.firstOrNull {ownsLine(it,r)}
    }

    private fun ownsLine(bubble:Bubble,r:Rect):Boolean {"""),
("if(!inside.intersect(r))return null","if(!inside.intersect(r))return false"),
("if(textArea<=0 || intersection.toFloat()/textArea<.78f)return null","if(textArea<=0 || intersection.toFloat()/textArea<.86f)return false"),
("if(area.width()<r.width()*1.04f || area.height()<r.height()*1.04f)return null\n        return bubble","""if(area.width()<r.width() || area.height()<r.height())return false
        var safe=0;var total=0
        for(iy in 0..8)for(ix in 0..12) {
            val x=r.left+(r.width()-1)*ix/12
            val y=r.top+(r.height()-1)*iy/8
            if(contains(bubble,x,y))safe++
            total++
        }
        return safe>=total*.84f && contains(bubble,r.centerX(),r.centerY())"""),
("if((r*30+g*59+bb*11)/100<128 && maxOf(r,g,bb)-minOf(r,g,bb)<70)","if(contains(bubble,(x/scale).toInt(),(y/scale).toInt()) &&\n                (r*30+g*59+bb*11)/100<128 && maxOf(r,g,bb)-minOf(r,g,bb)<70)"),
("fun textArea(bubble:Bubble):Rect? {","fun textArea(bubble:Bubble,aspect:Float=0f):Rect? {"),
("max(8,(25*scale).toInt()),max(7,(20*scale).toInt())) ?: return null","max(6,(14*scale).toInt()),max(6,(14*scale).toInt()),aspect) ?: return null"),
("if(right-left<20 || bottom-top<16)return null","if(right-left<12 || bottom-top<12)return null"),
])
# Generate width/height alternatives for irregular and tiny balloons; all
# candidate rectangles are contained in the same eroded closed mask.
edit(app/"ClosedBalloonMask.kt",[
("minW:Int,minH:Int):IntArray?","minW:Int,minH:Int,aspect:Float=0f):IntArray?"),
("val score=width.toLong()*height\n                    if(width>=minW && height>=minH && score>area) {\n                        area=score;best=intArrayOf(left,y-height+1,x,y+1)","""val fitW=if(aspect>0f)minOf(width,(height*aspect).toInt()) else width
                    val fitH=if(aspect>0f)minOf(height,(width/aspect).toInt()) else height
                    val score=fitW.toLong()*fitH
                    if(fitW>=minW && fitH>=minH && score>area) {
                        val l=left+(width-fitW)/2
                        val t=y-height+1+(height-fitH)/2
                        area=score;best=intArrayOf(l,t,l+fitW,t+fitH)""")
])
edit(app/"ResilientPageTranslator.kt",[
("private data class LocatedLine(val region:OcrRegion,val bubble:BalloonMaskDetector.Bubble)","private data class LocatedLine(val region:OcrRegion,val bubble:BalloonMaskDetector.Bubble,val pass:Int=0)"),
("        var rescanned=0","        var rescanned=0"),
("                    val parts=try {Tasks.await(ocr.recognize(large))} finally {if(large!==crop)large.recycle()}\n                    var any=false\n                    for(p in parts) {","""                    var any=false
                    val variants=ArrayList<Pair<Int,List<OcrRegion>>>()
                    try {
                        try {variants.add(1 to ocr.recognizeFocused(large))} catch(_:Exception) {}
                        // Mask out artwork before a second independent reading.
                        // Preserve original ink; only pixels outside the interior become white.
                        val isolated=large.copy(Bitmap.Config.ARGB_8888,true)
                        try {
                            val pixels=IntArray(isolated.width*isolated.height)
                            isolated.getPixels(pixels,0,isolated.width,0,0,isolated.width,isolated.height)
                            for(i in pixels.indices) {
                                val x=bounds.left+(i%isolated.width/sx).toInt()
                                val y=bounds.top+(i/isolated.width/sy).toInt()
                                if(!detector.contains(bubble,x,y))pixels[i]=android.graphics.Color.WHITE
                                else {
                                    val c=pixels[i]
                                    val lum=(android.graphics.Color.red(c)*30+
                                        android.graphics.Color.green(c)*59+
                                        android.graphics.Color.blue(c)*11)/100
                                    val v=((lum-128)*1.25f+128).toInt().coerceIn(0,255)
                                    pixels[i]=android.graphics.Color.rgb(v,v,v)
                                }
                            }
                            isolated.setPixels(pixels,0,isolated.width,0,0,isolated.width,isolated.height)
                            try {variants.add(2 to ocr.recognizeFocused(isolated))} catch(_:Exception) {}
                        } finally {isolated.recycle()}
                    } finally {if(large!==crop)large.recycle()}
                    for((pass,parts) in variants)for(p in parts) {"""),
("lines.add(LocatedLine(p.copy(boundingBox=absolute),bubble))","lines.add(LocatedLine(p.copy(boundingBox=absolute),bubble,pass))"),
("} finally {crop.recycle()}","} finally {if(crop!==bitmap)crop.recycle()}"),
])
p=app/"ResilientPageTranslator.kt"
s=p.read_text()
start=s.index("            val filtered=ArrayList<OcrRegion>()")
end=s.index("            if(filtered.isEmpty())continue",start)
s=s[:start]+"""            val clusters=ArrayList<MutableList<LocatedLine>>()
            for(line in items.sortedWith(compareBy<LocatedLine>{it.region.boundingBox.top}
                .thenBy{it.region.boundingBox.left})) {
                val r=line.region.boundingBox
                val cluster=clusters.firstOrNull {group -> group.any {old ->
                    val b=old.region.boundingBox
                    val vertical=abs(b.centerY()-r.centerY())<=minOf(b.height(),r.height())*.45f
                    vertical && overlapRatio(b,r)>.55f
                }}
                if(cluster==null)clusters.add(mutableListOf(line)) else cluster.add(line)
            }
            val filtered=ArrayList<OcrRegion>()
            for(cluster in clusters) {
                val choice=BalloonOcrConsensus.choose(cluster.map {
                    BalloonOcrConsensus.Reading(it.region.english,it.pass,it.region.reviewReason.isNotBlank())
                })
                val r=cluster[choice.index].region
                val union=Rect(r.boundingBox)
                // Preserve the ink coverage of all corroborating or partial
                // readings. Never merge lines from another balloon.
                for(other in cluster)union.union(other.region.boundingBox)
                filtered.add(r.copy(boundingBox=union,
                    reviewReason=if(choice.unresolved)"OCR line requires review" else ""))
            }
"""+s[end:]
# A recovered raw page line should not remain counted as unmatched if the
# same location is now represented by a safe focused reading.
s=s.replace("        val unresolved=missed.count {it.id !in grouped}\n        unmatched+=unresolved","""        val unresolved=missed.count {it.id !in grouped}
        unmatched=original.count {r -> englishText(r.english) &&
            detector.match(r.boundingBox)==null &&
            dialogue.none {d -> overlapRatio(d.boundingBox,r.boundingBox)>.85f &&
                compactEnglish(d.english).contains(compactEnglish(r.english))}}
        unmatched+=unresolved""")
p.write_text(s)
# Use exact owned line masks for rendering, avoiding an ambiguous union
# bounding box on connected/irregular speech balloons.
edit(app/"BubbleTextRenderer.kt",[
("val bubble=detector.match(item.bounds)\n            if(bubble==null || bubble.id in used) {skipped++;continue}\n            val area=detector.textArea(bubble)\n            if(area==null || area.width()<25 || area.height()<20) {skipped++;continue}\n            val layout=typeset(text,area.width(),area.height(),max(source.width,source.height))\n            if(layout==null) {skipped++;continue}","""val ink=if(item.ocrInkBounds.isEmpty())listOf(item.bounds) else item.ocrInkBounds
            val owners=ink.map {detector.match(it)}
            val bubble=owners.firstOrNull()
            if(bubble==null || bubble.id in used || owners.any {it?.id!=bubble.id}) {skipped++;continue}
            val pageSize=max(source.width,source.height)
            val fitted=listOf(0f,.7f,1f,1.35f,1.8f,2.5f).mapNotNull {aspect ->
                val candidate=detector.textArea(bubble,aspect) ?:return@mapNotNull null
                val lay=typeset(text,candidate.width(),candidate.height(),pageSize)
                    ?:return@mapNotNull null
                candidate to lay
            }.maxByOrNull {it.second.paint.textSize}
            if(fitted==null) {skipped++;continue}
            val (area,layout)=fitted"""),
("            val ink=if(item.ocrInkBounds.isEmpty())listOf(item.bounds) else item.ocrInkBounds\n            val patches","            val patches"),
("if(width<20 || height<16)return null","if(width<12 || height<12)return null"),
("while(size>=max(9f,pageSize*.006f))","while(size>=max(7f,pageSize*.0045f))"),
("typeface=Typeface.create(\"sans-serif\",Typeface.BOLD)","typeface=Typeface.create(\"sans-serif\",Typeface.NORMAL)"),
("                    if(minOf(r,g,b)<210 && maxOf(r,g,b)-minOf(r,g,b)<=52) {","                    if(minOf(r,g,b)<225 && maxOf(r,g,b)-minOf(r,g,b)<=65) {"),
("                    if(pixels[i]!=source.getPixel(x,y))out.setPixel(x,y,pixels[i])","                    if(detector.contains(bubble,x,y) && pixels[i]!=source.getPixel(x,y))out.setPixel(x,y,pixels[i])"),
])
for filename in ["ComicTranslateService.kt","ComicReaderActivity.kt"]:
    p=app/filename
    p.write_text(p.read_text().replace("v092","v093"))
test=root/"app/src/test/java/dev/comictranslate/cr/BalloonOcrConsensusTest.kt"
test.parent.mkdir(parents=True,exist_ok=True)
test.write_text("""package dev.comictranslate.cr
import org.junit.Test
import org.junit.Assert.*
class BalloonOcrConsensusTest {
    @Test fun corroborationResolvesPageDisagreement() {
        val c=BalloonOcrConsensus.choose(listOf(
            BalloonOcrConsensus.Reading("THE BUS",0,true),
            BalloonOcrConsensus.Reading("THE BUG",1,false),
            BalloonOcrConsensus.Reading("THE BUG",2,false)))
        assertEquals(1,c.index)
        assertFalse(c.unresolved)
    }
    @Test fun incompatibleReadingsRemainUnresolved() {
        val c=BalloonOcrConsensus.choose(listOf(
            BalloonOcrConsensus.Reading("THE BUS",1,false),
            BalloonOcrConsensus.Reading("THE BUG",2,false)))
        assertTrue(c.unresolved)
    }
    @Test fun partialReadingCannotWinOverFullerEvidence() {
        val c=BalloonOcrConsensus.choose(listOf(
            BalloonOcrConsensus.Reading("THE BUS",0,false),
            BalloonOcrConsensus.Reading("THE BUS",1,false),
            BalloonOcrConsensus.Reading("THE BUS IS HERE",2,false)))
        assertTrue(c.unresolved)
    }
}
""")
gradle=root/"app/build.gradle.kts"
if gradle.exists():
    s=gradle.read_text()
    s=re.sub(r'versionName\s*=\s*"[^"]+"','versionName = "0.9.3"',s)
    gradle.write_text(s)
print("CR 0.9.3: isolated OCR passes, line consensus, strict mask ownership and layout alternatives")
