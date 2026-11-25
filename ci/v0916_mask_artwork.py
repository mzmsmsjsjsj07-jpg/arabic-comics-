from pathlib import Path
import sys,re,shutil
root=Path(sys.argv[1])
app=root/"app/src/main/java/dev/comictranslate/cr"
p=app/"ClosedBalloonMask.kt"
s=p.read_text()
old="        val safe=BooleanArray(owned.size)"
new="""        // Small enclosed holes can be glyphs. Large holes may contain artwork.
        val seen=BooleanArray(owned.size)
        val maxHole=maxOf(24,(owned.count {it}*.08).toInt())
        for(seed in owned.indices) {
            if(owned[seed] || outside[seed] || seen[seed])continue
            read=0;write=1;queue[0]=seed;seen[seed]=true
            while(read<write) {
                val i=queue[read++];val x=i%w;val y=i/w
                for(dy in -1..1)for(dx in -1..1) {
                    val nx=x+dx;val ny=y+dy
                    if(nx !in 0 until w || ny !in 0 until h)continue
                    val j=ny*w+nx
                    if(!owned[j] && !outside[j] && !seen[j]) {
                        seen[j]=true;queue[write++]=j
                    }
                }
            }
            if(write>maxHole)for(k in 0 until write)outside[queue[k]]=true
        }
        val safe=BooleanArray(owned.size)"""
assert s.count(old)==1
p.write_text(s.replace(old,new))
t=root/"app/src/test/java/dev/comictranslate/cr/MaskArtworkTest.kt"
t.parent.mkdir(parents=True,exist_ok=True)
shutil.copyfile("ci/MaskArtworkTest.kt",t)
for name in ("ComicTranslateService.kt","ComicReaderActivity.kt"):
    p=app/name
    p.write_text(p.read_text().replace("v0915","v0916"))
p=root/"app/build.gradle.kts"
s=p.read_text()
s,n=re.subn(r'(\bversionCode\s*=\s*)\d+',r'\g<1>23',s);assert n==1
s,n=re.subn(r'\bversionName\s*=\s*"[^"]+"','versionName = "0.9.16"',s);assert n==1
p.write_text(s)
