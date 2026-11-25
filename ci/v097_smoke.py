from pathlib import Path
import sys,json,importlib.util
import onnxruntime as ort
from PIL import Image,ImageDraw,ImageFont
root=Path(sys.argv[1])/"comicbot/src/main/assets"
for path in [root/"models/det/inference.onnx",root/"models/rec/inference.onnx",*sorted((root/"baberu").glob("*.onnx"))]:
    options=ort.SessionOptions()
    options.intra_op_num_threads=2
    session=ort.InferenceSession(str(path),options,providers=["CPUExecutionProvider"])
    print(path.name,[(i.name,i.shape) for i in session.get_inputs()])
    del session
spec=importlib.util.spec_from_file_location("reference",Path("ci/v097/reference_infer.py"))
ref=importlib.util.module_from_spec(spec)
spec.loader.exec_module(ref)
reader=ref.BaberuOnnxOCR(root/"baberu",root/"baberu",vision="vision_int4.onnx")
img=Image.new("RGB",(320,160),"white")
font=ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",28)
ImageDraw.Draw(img).multiline_text((30,30),"HELLO\nTHERE!",fill="black",font=font,spacing=8)
text=reader(img)
print("Specialist smoke OCR:",text)
assert "HELLO" in text.upper() and "THERE" in text.upper(),text
