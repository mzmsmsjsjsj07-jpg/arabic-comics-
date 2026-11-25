from pathlib import Path
import sys,re,shutil
root=Path(sys.argv[1])
app=root/"app/src/main/java/dev/comictranslate/cr"
def edit(p,old,new,n=1):
    s=p.read_text()
    assert s.count(old)==n,(p.name,old,s.count(old))
    p.write_text(s.replace(old,new))
p=app/"BalloonColorPolicy.kt"
edit(p,"    fun compatible",'''    fun dark(background:Int)=luma(background)<=100
    fun contrast(background:Int,ink:Int)=if(dark(background))luma(ink)-luma(background) else luma(background)-luma(ink)
    fun compatible''')
p=app/"BalloonMaskDetector.kt"
edit(p,"if(brightness>=145 && (chroma<=85 || brightness>=155))mask[i]=1","if(brightness>=145 && (chroma<=85 || brightness>=155))mask[i]=1\n            else if(brightness<=100)mask[i]=2")
edit(p,"mask[n].toInt()!=0 && labels[n]==0","mask[n]==mask[seed] && labels[n]==0",4)
edit(p,"val referenceLum=BalloonColorPolicy.luma(reference)","if(BalloonColorPolicy.dark(reference))return 0f // Dark candidates need actual OCR evidence.")
edit(p,"if(referenceLum-(r*30+g*59+bb*11)/100>=40)","if(BalloonColorPolicy.contrast(reference,p)>=40)")
p=app/"InkCleanup.kt"
edit(p,"lum(background)-lum(source[it])","BalloonColorPolicy.contrast(background,source[it])")
p=app/"BubbleTextRenderer.kt"
edit(p,"            val fit=listOf",'''            val background=detector.background(bubble)
            if(background==null) {skip("خلفية غير متجانسة");continue}
            val fit=listOf''')
edit(p,"max(source.width,source.height))","max(source.width,source.height),background)")
edit(p,'''            val (area,layout)=fit
            val background=detector.background(bubble)
            if(background==null) {skip("خلفية غير متجانسة");continue}''',"            val (area,layout)=fit")
edit(p,"height:Int,pageSize:Int):StaticLayout?","height:Int,pageSize:Int,background:Int):StaticLayout?")
edit(p,"color=Color.rgb(19,24,32)","color=if(BalloonColorPolicy.dark(background))Color.WHITE else Color.rgb(19,24,32)")
for name in ("ComicTranslateService.kt","ComicReaderActivity.kt"):
    p=app/name
    p.write_text(p.read_text().replace("v0912","v0913"))
p=root/"app/build.gradle.kts"
s=p.read_text()
s,n=re.subn(r'(\bversionCode\s*=\s*)\d+',r'\g<1>20',s);assert n==1
s,n=re.subn(r'\bversionName\s*=\s*"[^"]+"','versionName = "0.9.13"',s);assert n==1
p.write_text(s)
t=root/"app/src/test/java/dev/comictranslate/cr/DarkBalloonTest.kt"
t.parent.mkdir(parents=True,exist_ok=True)
shutil.copyfile("ci/DarkBalloonTest.kt",t)
