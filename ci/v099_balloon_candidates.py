from pathlib import Path
import sys,shutil
root=Path(sys.argv[1])
app=root/"app/src/main/java/dev/comictranslate/cr"
def change(path,old,new):
    text=path.read_text()
    assert text.count(old)==1,(path.name,old[:100],text.count(old))
    path.write_text(text.replace(old,new))
shutil.copyfile("ci/BalloonCandidatePolicy.kt",app/"BalloonCandidatePolicy.kt")
test=root/"app/src/test/java/dev/comictranslate/cr/BalloonCandidatePolicyTest.kt"
test.parent.mkdir(parents=True,exist_ok=True)
shutil.copyfile("ci/BalloonCandidatePolicyTest.kt",test)
p=app/"BalloonMaskDetector.kt"
change(p,'''            val density=component.area.toFloat()/(bw*bh)
            if(!component.touchesEdge && bw in 10..(w*.60f).toInt() &&
                bh in 8..(h*.28f).toInt() && component.area>=45 &&
                density>=.18f && bw.toFloat()/bh in .35f..9.0f)components.add(component)''',
'''            if(BalloonCandidatePolicy.proposal(bw,bh,w,h,component.area,component.touchesEdge))
                components.add(component)''')
change(p,'''    fun textLikelihood(bubble:Bubble):Float {
        val b=bubble.bounds''','''    fun textLikelihood(bubble:Bubble):Float {
        val b=bubble.bounds
        // Large components require positive OCR evidence; don't infer dialogue
        // solely from artwork or background color.
        if(BalloonCandidatePolicy.requiresOcr(b.width(),b.height(),width,height))return 0f
        val inside=mask(bubble)''')
change(p,'''        for(y in y0..y1 step 2) for(x in x0..x1 step 2) {
            val p=colorPixels[y*w+x]''','''        for(y in y0..y1 step 2) for(x in x0..x1 step 2) {
            val xx=x-inside.x;val yy=y-inside.y
            if(xx !in 0 until inside.w || yy !in 0 until inside.h || !inside.safe[yy*inside.w+xx])continue
            val p=colorPixels[y*w+x]''')
# Bump the page cache version because the accepted balloon candidates changed.
for name in ("ComicTranslateService.kt","ComicReaderActivity.kt"):
    p=app/name
    text=p.read_text()
    p.write_text(text.replace("v098","v099"))
p=root/"app/build.gradle.kts"
import re
s=p.read_text()
s,n=re.subn(r'(\bversionCode\s*=\s*)\d+',r'\g<1>16',s);assert n==1
s,n=re.subn(r'\bversionName\s*=\s*"[^"]+"','versionName = "0.9.9"',s);assert n==1
p.write_text(s)
print("CR 0.9.9: OCR-backed wide and tall balloon proposals, mask-only text likelihood")
