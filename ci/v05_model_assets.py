#!/usr/bin/env python3
"""Fetch PINNED, open-licensed OPUS MT model files *during APK build*.
The model is packaged inside the APK. End users NEVER download model weights.
This build step verifies content sizes and writes a SHA-256 manifest that the
app checks before initializing ONNX Runtime.
"""
from pathlib import Path
import hashlib
import os
import time
import urllib.request
import sys

root=Path(sys.argv[1]).resolve()
assets=root/"app/src/main/assets/opus"
assets.mkdir(parents=True,exist_ok=True)

model="https://huggingface.co/ukrbublik/opus-mt-en-ar-int8-shift-att/resolve/3d397e6d17aa0713fa6ddb33a8bb3fbe61ac62dd/"
tokenizer="https://huggingface.co/Helsinki-NLP/opus-mt-en-ar/resolve/03087980e8ce753d64b3248ed0a912444545b840/"
parts=[
    ("encoder_model_quantized.onnx",model,8_000_000,150_000_000),
    ("decoder_model_quantized.onnx",model,8_000_000,180_000_000),
    ("source.spm",tokenizer,10_000,5_000_000),
    ("target.spm",tokenizer,10_000,5_000_000),
    ("vocab.json",tokenizer,100_000,20_000_000),
]

manifest=[]
for name,base,minimum,maximum in parts:
    file=assets/name
    tmp=assets/(name+".part")
    for attempt in range(1,6):
        try:
            if not (file.is_file() and minimum <= file.stat().st_size <= maximum):
                req=urllib.request.Request(base+name+"?download=true",
                    headers={"User-Agent":"CR-ComicBot-Android-Build/0.5"})
                print("Fetching bundled weight "+name+" (try "+str(attempt)+")",flush=True)
                count=0
                digest=hashlib.sha256()
                with urllib.request.urlopen(req,timeout=120) as response, tmp.open("wb") as sink:
                    while True:
                        block=response.read(1024*1024)
                        if not block:break
                        count+=len(block)
                        if count>maximum:raise RuntimeError(name+" exceeded size limit")
                        sink.write(block)
                        digest.update(block)
                if not minimum<=count<=maximum:
                    raise RuntimeError("Unexpected size "+name+": "+str(count))
                os.replace(tmp,file)
            digest=hashlib.sha256()
            with file.open("rb") as source:
                while True:
                    block=source.read(1024*1024)
                    if not block:break
                    digest.update(block)
            manifest.append(digest.hexdigest()+" "+name)
            print("Verified "+name+" "+str(file.stat().st_size)+" bytes",flush=True)
            break
        except Exception as error:
            tmp.unlink(missing_ok=True)
            if attempt>=5:raise
            print("Retrying "+name+" after: "+str(error),flush=True)
            time.sleep(min(20,3*attempt))
(assets/"checksums.txt").write_text("\n".join(manifest)+"\n",encoding="utf8")
print("Bundled OPUS-MT files verified: "+str(sum((assets/n).stat().st_size for n,*_ in parts))+" bytes",flush=True)
