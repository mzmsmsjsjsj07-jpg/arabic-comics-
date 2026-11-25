"""Model-level CPU regression. Not a test of the Android/Kotlin wrapper."""
from pathlib import Path
import sys,json,re,math
import numpy as np
import onnxruntime as ort
import yaml
from PIL import Image,ImageDraw,ImageFont
root=Path(sys.argv[1])/"comicbot/src/main/assets/models"
out=Path(sys.argv[2]);out.parent.mkdir(parents=True,exist_ok=True)
options=ort.SessionOptions()
options.intra_op_num_threads=2
det=ort.InferenceSession(str(root/"det/inference.onnx"),options,providers=["CPUExecutionProvider"])
rec=ort.InferenceSession(str(root/"rec/inference.onnx"),options,providers=["CPUExecutionProvider"])
chars=yaml.safe_load((root/"rec/inference.yml").read_text())["PostProcess"]["character_dict"]
if not chars or chars[-1]!=" ": chars.append(" ")
def normalize(s):return re.sub(r"[^A-Z0-9]","",s.upper())
def recognize(crop):
    w,h=crop.size
    a=np.asarray(crop.resize((math.ceil(48*w/h),48),Image.Resampling.BILINEAR),dtype=np.float32)
    x=np.ascontiguousarray((a/127.5-1).transpose(2,0,1)[None])
    y=rec.run(None,{rec.get_inputs()[0].name:x})[0]
    assert y.ndim==3 and y.shape[-1] in (len(chars),len(chars)+1), (y.shape,len(chars))
    ids=y[0].argmax(axis=-1)
    prev=-1;result=[]
    for idx in ids:
        if idx!=prev and 0<idx<=len(chars):result.append(str(chars[idx-1]))
        prev=idx
    return "".join(result)
fontdir=Path("/usr/share/fonts/truetype/dejavu")
cases=[("bold",fontdir/"DejaVuSans-Bold.ttf",["HELLO THERE","KEEP GOING"]),
       ("regular",fontdir/"DejaVuSans.ttf",["WHERE ARE WE","I CAN HELP"]),
       ("italic",fontdir/"DejaVuSans-Oblique.ttf",["LOOK OUT","NOT TODAY"])]
records=[]
for name,fontpath,lines in cases:
    page=Image.new("RGB",(640,384),"white")
    d=ImageDraw.Draw(page)
    d.ellipse((30,24,610,360),outline="black",width=3)
    font=ImageFont.truetype(str(fontpath),32)
    boxes=[]
    for i,line in enumerate(lines):
        x,y=85,112+i*80
        d.text((x,y),line,font=font,fill="black")
        boxes.append(d.textbbox((x,y),line,font=font))
    a=np.asarray(page,dtype=np.float32)/255
    a=(a[:,:,::-1]-np.array([.485,.456,.406],dtype=np.float32))/np.array([.229,.224,.225],dtype=np.float32)
    x=np.ascontiguousarray(a.transpose(2,0,1)[None])
    prob=np.squeeze(det.run(None,{det.get_inputs()[0].name:x})[0])
    assert prob.ndim==2,prob.shape
    ph,pw=prob.shape
    for line,(l,t,r,b) in zip(lines,boxes):
        roi=prob[max(0,int(t*ph/384)):math.ceil(b*ph/384),max(0,int(l*pw/640)):math.ceil(r*pw/640)]
        assert roi.size
        # Coverage is a detector heatmap diagnostic, not SDK bounding-box recall.
        coverage=float(np.mean(roi>.22))
        crop=page.crop((max(0,l-7),max(0,t-7),min(640,r+7),min(384,b+7)))
        actual=recognize(crop)
        records.append({"style":name,"expected":line,"recognized":actual,"heatmap_peak":float(roi.max()),"heatmap_coverage":coverage,"recognition_exact":normalize(actual)==normalize(line)})
out.write_text(json.dumps({"scope":"synthetic line crop recognition and detector heatmap only; no Android or real-page verification","cases":records},indent=2))
print(out.read_text())
assert all(r["heatmap_peak"]>.22 for r in records),"Detector failed to respond to at least one line"
assert all(r["recognition_exact"] for r in records if r["style"]=="bold"),"Bold baseline recognition failed"
