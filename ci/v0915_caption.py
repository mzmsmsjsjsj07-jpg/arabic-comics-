from pathlib import Path
import sys,re,shutil
root=Path(sys.argv[1])
app=root/"app/src/main/java/dev/comictranslate/cr"
p=app/"BalloonMaskDetector.kt"
s=p.read_text()
old='''            if(BalloonCandidatePolicy.proposal(bw,bh,w,h,component.area,component.touchesEdge))
                components.add(component)'''
new='''            val edges=listOf(component.left==0,component.top==0,
                component.right==w-1,component.bottom==h-1).count{it}
            if(BalloonCandidatePolicy.proposal(bw,bh,w,h,component.area,component.touchesEdge) ||
                CaptionCandidatePolicy.edgeCaption(bw,bh,w,h,component.area,edges))
                components.add(component)'''
assert s.count(old)==1
s=s.replace(old,new)
old="if(BalloonCandidatePolicy.requiresOcr(b.width(),b.height(),width,height))return 0f"
assert s.count(old)==1
s=s.replace(old,"if(bubble.touchesEdge || BalloonCandidatePolicy.requiresOcr(b.width(),b.height(),width,height))return 0f")
p.write_text(s)
shutil.copyfile("ci/CaptionCandidatePolicy.kt",app/"CaptionCandidatePolicy.kt")
t=root/"app/src/test/java/dev/comictranslate/cr/CaptionCandidatePolicyTest.kt"
t.parent.mkdir(parents=True,exist_ok=True)
shutil.copyfile("ci/CaptionCandidatePolicyTest.kt",t)
for name in ("ComicTranslateService.kt","ComicReaderActivity.kt"):
    p=app/name
    p.write_text(p.read_text().replace("v0914","v0915"))
p=root/"app/build.gradle.kts"
s=p.read_text()
s,n=re.subn(r'(\bversionCode\s*=\s*)\d+',r'\g<1>22',s);assert n==1
s,n=re.subn(r'\bversionName\s*=\s*"[^"]+"','versionName = "0.9.15"',s);assert n==1
p.write_text(s)
