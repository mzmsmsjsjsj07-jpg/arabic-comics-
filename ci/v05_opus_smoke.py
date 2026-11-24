#!/usr/bin/env python3
"""Smoke-check exact bundled ONNX encoder/decoder+SentencePiece offline.
This checks model graph compatibility and basic non-empty Arabic output.
It does not measure the accuracy of comics/dialogue or prove Android JNI works.
"""
from pathlib import Path
import sys
import json
import numpy as np
import sentencepiece as spm
import onnxruntime as ort

asset=Path(sys.argv[1]).resolve()/"app/src/main/assets/opus"
vocab=json.loads((asset/"vocab.json").read_text("utf-8"))
reverse={int(v):k for k,v in vocab.items()}
source=spm.SentencePieceProcessor(model_file=str(asset/"source.spm"))
target=spm.SentencePieceProcessor(model_file=str(asset/"target.spm"))
encoder=ort.InferenceSession(str(asset/"encoder_model_quantized.onnx"),
    providers=["CPUExecutionProvider"])
decoder=ort.InferenceSession(str(asset/"decoder_model_quantized.onnx"),
    providers=["CPUExecutionProvider"])
print("Encoder inputs:",[(v.name,v.shape) for v in encoder.get_inputs()],flush=True)
print("Decoder inputs:",[(v.name,v.shape) for v in decoder.get_inputs()],flush=True)
print("Decoder outputs:",[(v.name,v.shape) for v in decoder.get_outputs()],flush=True)

def translate(text):
    source_pieces=source.encode(text,out_type=str)
    ids=[int(vocab[">>ara<<"])] + [int(vocab.get(p,vocab["<unk>"])) for p in source_pieces] + [int(vocab["</s>"])]
    src_ids=np.array([ids],dtype=np.int64)
    attention=np.ones_like(src_ids)
    hidden=encoder.run(None,{"input_ids":src_ids,"attention_mask":attention})[0]
    tokens=[62801]
    generated=[]
    for _ in range(64):
        inputs={}
        for info in decoder.get_inputs():
            name=info.name
            normalized=name.lower()
            if normalized in ("input_ids","decoder_input_ids"):
                inputs[name]=np.array([tokens],dtype=np.int64)
            elif "encoder" in normalized and "attention_mask" in normalized:
                inputs[name]=attention
            elif "encoder" in normalized and ("hidden" in normalized or "state" in normalized):
                inputs[name]=hidden
            else:raise RuntimeError("Unsupported decoder input: "+name)
        result=decoder.run(None,inputs)
        next_id=int(np.argmax(result[0][0,-1]))
        if next_id==int(vocab["</s>"]):break
        generated.append(next_id)
        tokens.append(next_id)
    pieces=[reverse.get(t,"<unk>") for t in generated if t!=int(vocab["<unk>"])]
    return target.decode(pieces).strip()

for text in ["Hello, my friend.","I have been such a fool."]:
    output=translate(text)
    print("EN:",text,"\nAR:",output,flush=True)
    assert output and any('\u0621'<=c<='\u064A' for c in output), (
        "Model did not produce Arabic output; check tokenizer/ONNX compatibility"
    )
print("OPUS-MT standalone ONNX Arabic smoke test PASSED",flush=True)
