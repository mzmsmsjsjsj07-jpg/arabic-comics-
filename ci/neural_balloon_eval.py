"""Local-only BubblePop evaluation; no comic uploads. Apache-2.0 upstream."""
import argparse, io, json, zipfile, time
from pathlib import Path
import numpy as np
import cv2
import onnxruntime as ort
from PIL import Image
def detect(session, image):
    w,h=image.size
    scale=min(768/w,1024/h)
    rw,rh=max(1,round(w*scale)),max(1,round(h*scale))
    x,y=(768-rw)//2,(1024-rh)//2
    canvas=Image.new("RGB",(768,1024),"white")
    canvas.paste(image.resize((rw,rh),Image.Resampling.BILINEAR),(x,y))
    rgb=np.asarray(canvas,dtype=np.float32)
    a=((rgb @ np.array([.299,.587,.114],np.float32))/255-.449)/.226
    logits=session.run(None,{session.get_inputs()[0].name:a[None,:,:,None]})[0]
    assert logits.shape==(1,1024,768,3), logits.shape
    assert np.isfinite(logits).all()
    p=1/(1+np.exp(-np.clip(logits[0,y:y+rh,x:x+rw],-30,30)))
    fg=(p[:,:,0]>=.5).astype(np.uint8)
    # Boundary channel creates separate seeds; watershed restores the interiors.
    seeds=((fg>0)&(p[:,:,1]<.35)).astype(np.uint8)
    n,marks,stats,_=cv2.connectedComponentsWithStats(seeds,8)
    labels=np.ones(fg.shape,np.int32)
    labels[fg>0]=0
    index=2
    for i in range(1,n):
        if stats[i,cv2.CC_STAT_AREA]>=20:
            labels[marks==i]=index
            index+=1
    if index==2: return []
    cost=np.uint8(np.clip(p[:,:,1]*255,0,255))
    cv2.watershed(cv2.cvtColor(cost,cv2.COLOR_GRAY2BGR),labels)
    result=[]
    for i in range(2,index):
        mask=(labels==i)&(fg>0)
        if mask.sum()<30: continue
        score=float(((p[:,:,0]+p[:,:,2])/2)[mask].mean())
        if score<.55: continue
        yy,xx=np.where(mask)
        result.append({"box":[int(xx.min()*w/rw),int(yy.min()*h/rh),int((xx.max()+1)*w/rw),int((yy.max()+1)*h/rh)],"score":round(score,4)})
    return result
def main():
    p=argparse.ArgumentParser()
    p.add_argument("--model",required=True)
    p.add_argument("--cbz",required=True)
    p.add_argument("--output",required=True)
    args=p.parse_args()
    session=ort.InferenceSession(args.model,providers=["CPUExecutionProvider"])
    results=[]
    with zipfile.ZipFile(args.cbz) as z:
        names=sorted(n for n in z.namelist() if n.lower().endswith((".jpg",".jpeg",".png",".webp")) and not n.startswith("__MACOSX"))
        for i,n in enumerate(names,1):
            image=Image.open(io.BytesIO(z.read(n))).convert("RGB")
            start=time.perf_counter()
            boxes=detect(session,image)
            results.append({"page":i,"file":n,"ms":round((time.perf_counter()-start)*1000),"detections":boxes})
    Path(args.output).write_text(json.dumps(results,indent=2))
if __name__=="__main__": main()
