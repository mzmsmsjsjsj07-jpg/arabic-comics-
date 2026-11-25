from pathlib import Path
import sys,shutil,re
root=Path(sys.argv[1])
app=root/"app/src/main/java/dev/comictranslate/cr"
shutil.copyfile("ci/BalloonOwnership.kt",app/"BalloonOwnership.kt")
test=root/"app/src/test/java/dev/comictranslate/cr/BalloonOwnershipTest.kt"
test.parent.mkdir(parents=True,exist_ok=True)
shutil.copyfile("ci/BalloonOwnershipTest.kt",test)
p=app/"BalloonMaskDetector.kt"
s=p.read_text()
old='''            if(fraction<.78f)return@mapNotNull null
            if(!b.bounds.contains(r.centerX(),r.centerY()))return@mapNotNull null
            var owned=0
            for(iy in 0..8)for(ix in 0..8) {
                val x=r.left+(r.width()-1)*ix/8
                val y=r.top+(r.height()-1)*iy/8
                if(contains(b,x,y))owned++
            }
            if(owned<47 || !contains(b,r.centerX(),r.centerY()))return@mapNotNull null
            b to (owned+(votes[b.id]?:0)*.35f)'''
new='''            if(fraction<.72f)return@mapNotNull null
            var owned=0
            var central=0
            for(iy in 0..8)for(ix in 0..8) {
                val x=r.left+(r.width()-1)*ix/8
                val y=r.top+(r.height()-1)*iy/8
                if(contains(b,x,y)) {
                    owned++
                    if(ix in 2..6 && iy in 2..6)central++
                }
            }
            val score=BalloonOwnership.score(fraction,owned,central,votes[b.id]?:0)
                ?:return@mapNotNull null
            b to score'''
assert s.count(old)==1
s=s.replace(old,new)
old="if(ranked.size>1 && best.second-ranked[1].second<6f)return null"
assert s.count(old)==1
s=s.replace(old,"if(!BalloonOwnership.unambiguous(best.second,ranked.getOrNull(1)?.second))return null")
p.write_text(s)
for name in ("ComicTranslateService.kt","ComicReaderActivity.kt"):
    p=app/name
    p.write_text(p.read_text().replace("v0910","v0911"))
p=root/"app/build.gradle.kts"
s=p.read_text()
s,n=re.subn(r'(\bversionCode\s*=\s*)\d+',r'\g<1>18',s);assert n==1
s,n=re.subn(r'\bversionName\s*=\s*"[^"]+"','versionName = "0.9.11"',s);assert n==1
p.write_text(s)
