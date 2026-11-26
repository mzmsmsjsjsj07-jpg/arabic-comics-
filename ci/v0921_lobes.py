from pathlib import Path
import sys,re,shutil
root=Path(sys.argv[1])
app=root/"app/src/main/java/dev/comictranslate/cr"
p=app/"BalloonMaskDetector.kt"
s=p.read_text()
old="        bubbles=components.map {c ->"
new="""        // Split only geometrically convincing connected lobes. Both analyzer
        // and renderer construct this detector, so ownership stays consistent.
        fun split(c:MutableBubble,depth:Int):List<MutableBubble> {
            if(depth>=3 || c.touchesEdge)return listOf(c)
            val cw=c.right-c.left+1;val ch=c.bottom-c.top+1
            if(cw<24 || ch<24)return listOf(c)
            val owned=BooleanArray(cw*ch){i->labels[(c.top+i/cw)*w+c.left+i%cw]==c.id}
            // Pad the local mask so the existing interior routine can identify
            // outside space and glyph holes.
            val pw=cw+4;val ph=ch+4
            val padded=BooleanArray(pw*ph){i->
                val x=i%pw-2;val y=i/pw-2
                x in 0 until cw && y in 0 until ch && owned[y*cw+x]
            }
            val safe=ClosedBalloonMask.interior(padded,pw,ph)
            val cut=BalloonLobes.find(safe,pw,ph) ?:return listOf(c)
            val at=cut.at-2
            fun side(x:Int,y:Int)=if(cut.vertical)x<at else y<at
            fun component(first:Boolean,id:Int):MutableBubble {
                val b=MutableBubble(id,w,h,-1,-1,0,false)
                for(i in owned.indices)if(owned[i] && side(i%cw,i/cw)==first) {
                    val x=c.left+i%cw;val y=c.top+i/cw
                    b.left=min(b.left,x);b.right=max(b.right,x)
                    b.top=min(b.top,y);b.bottom=max(b.bottom,y);b.area++
                }
                return b
            }
            val a=component(true,c.id);val b=component(false,nextId+1)
            fun valid(v:MutableBubble)=v.area>=c.area*.18 &&
                v.right-v.left+1>=12 && v.bottom-v.top+1>=12
            if(!valid(a)||!valid(b))return listOf(c)
            nextId++
            for(i in owned.indices)if(owned[i] && !side(i%cw,i/cw))
                labels[(c.top+i/cw)*w+c.left+i%cw]=b.id
            return split(a,depth+1)+split(b,depth+1)
        }
        bubbles=components.flatMap {split(it,0)}.map {c ->"""
assert s.count(old)==1
p.write_text(s.replace(old,new))
shutil.copyfile("ci/BalloonLobes.kt",app/"BalloonLobes.kt")
t=root/"app/src/test/java/dev/comictranslate/cr/BalloonLobesTest.kt"
t.parent.mkdir(parents=True,exist_ok=True)
shutil.copyfile("ci/BalloonLobesTest.kt",t)
for name in ("ComicTranslateService.kt","ComicReaderActivity.kt"):
    p=app/name
    p.write_text(p.read_text().replace("v0919","v0921"))
p=root/"app/build.gradle.kts"
s=p.read_text()
s,n=re.subn(r'(\bversionCode\s*=\s*)\d+',r'\g<1>28',s);assert n==1
s,n=re.subn(r'\bversionName\s*=\s*"[^"]+"','versionName = "0.9.21"',s);assert n==1
p.write_text(s)
