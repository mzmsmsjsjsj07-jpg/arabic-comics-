#!/usr/bin/env python3
"""Allow narrow small white comic balloons; keep extra OCR candidates conservative."""
from pathlib import Path
import sys
base=Path(sys.argv[1]).resolve()/'app/src/main/java/dev/comictranslate/cr'
p=base/'BalloonMaskDetector.kt'
s=p.read_text('utf8')
a='''bw in 30..(w*.53f).toInt() &&
                bh in 18..(h*.24f).toInt() && component.area>=250 &&
                density>=.28f && bw.toFloat()/bh in .75f..7.5f'''
b='''bw in 18..(w*.53f).toInt() &&
                bh in 15..(h*.24f).toInt() && component.area>=85 &&
                density>=.16f && bw.toFloat()/bh in .40f..8.5f'''
assert s.count(a)==1
p.write_text(s.replace(a,b),'utf8')
p=base/'ResilientPageTranslator.kt'
s=p.read_text('utf8')
a='''it.id !in covered && it.bounds.width()>=38 &&
                it.bounds.height()>=27 && detector.textLikelihood(it)>.018f'''
b='''it.id !in covered && it.bounds.width()>=32 &&
                it.bounds.height()>=22 && it.density>=.19f &&
                it.pixelCount>=250 && detector.textLikelihood(it)>.018f'''
assert s.count(a)==1
p.write_text(s.replace(a,b),'utf8')
print('Small balloon regression fix applied')
