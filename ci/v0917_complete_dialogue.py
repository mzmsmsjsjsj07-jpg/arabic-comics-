from pathlib import Path
import sys,re,shutil
root=Path(sys.argv[1])
app=root/"app/src/main/java/dev/comictranslate/cr"
p=app/"OpusOnnxBackend.kt"
s=p.read_text()
old='''            if(english.isBlank())return@Callable ""
            val ids=checkNotNull(tokenizer).encodeEnglishWithArabicTargetTag(english.take(1800))
            check(ids.size in 2..256){"النص طويل جداً"}'''
new='''            CompleteDialogue.translate(english,::translateComplete)
        })
    }

    private fun translateComplete(english:String):String {
            if(closed.get())throw InterruptedException("المترجم مغلق")
            if(english.length>1800)throw TranslationLimitException("النص طويل جداً")
            val ids=checkNotNull(tokenizer).encodeEnglishWithArabicTargetTag(english)
            if(ids.size>256)throw TranslationLimitException("النص طويل جداً")
            check(ids.size>=2){"النص غير صالح"}'''
assert s.count(old)==1
s=s.replace(old,new)
s=s.replace('            OnnxTensor.createTensor(env,arrayOf(ids)).use { source ->','            return OnnxTensor.createTensor(env,arrayOf(ids)).use { source ->',1)
s=s.replace('                            for(step in 0 until 96) {','                            for(step in 0 until 96) {\n                                if(closed.get())throw InterruptedException("المترجم مغلق")',1)
assert s.count("return@Callable answer")==1
s=s.replace("return@Callable answer","return answer")
old='''                            val answer=decodeGenerated(generated)
                            check(answer.isNotBlank()){"ترجمة فارغة"}
                            answer
                        }
                    }
                }
            }
        })
    }'''
new='''                            throw TranslationLimitException("لم تكتمل الترجمة ضمن حد الرموز")
                        }
                    }
                }
            }
    }'''
assert s.count(old)==1
p.write_text(s.replace(old,new))
shutil.copyfile("ci/CompleteDialogue.kt",app/"CompleteDialogue.kt")
t=root/"app/src/test/java/dev/comictranslate/cr/CompleteDialogueTest.kt"
t.parent.mkdir(parents=True,exist_ok=True)
shutil.copyfile("ci/CompleteDialogueTest.kt",t)
for name in ("ComicTranslateService.kt","ComicReaderActivity.kt"):
    p=app/name
    p.write_text(p.read_text().replace("v0916","v0917"))
p=root/"app/build.gradle.kts"
s=p.read_text()
s,n=re.subn(r'(\bversionCode\s*=\s*)\d+',r'\g<1>24',s);assert n==1
s,n=re.subn(r'\bversionName\s*=\s*"[^"]+"','versionName = "0.9.17"',s);assert n==1
p.write_text(s)
