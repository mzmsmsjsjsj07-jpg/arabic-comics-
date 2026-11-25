from pathlib import Path
import sys
root=Path(sys.argv[1])
p=root/"app/src/main/java/dev/comictranslate/cr/OpusOnnxBackend.kt"
s=p.read_text()
old='''                try {
                    val env=OrtEnvironment.getEnvironment()
                    val options=OrtSession.SessionOptions().apply {
                        setIntraOpNumThreads(2)
                        setInterOpNumThreads(1)
                    }
                    val enc=env.createSession(File(home,"encoder_model_quantized.onnx").absolutePath,options)
                    val dec=env.createSession(File(home,"decoder_model_quantized.onnx").absolutePath,options)
                    environment=env;encoder=enc;decoder=dec;tokenizer=tok;ready=true
                } catch(error:Exception) {tok.close();throw error}'''
new='''                var enc:OrtSession?=null
                var dec:OrtSession?=null
                try {
                    val env=OrtEnvironment.getEnvironment()
                    OrtSession.SessionOptions().use {options ->
                        options.setIntraOpNumThreads(2)
                        options.setInterOpNumThreads(1)
                        enc=env.createSession(File(home,"encoder_model_quantized.onnx").absolutePath,options)
                        dec=env.createSession(File(home,"decoder_model_quantized.onnx").absolutePath,options)
                    }
                    environment=env;encoder=enc;decoder=dec;tokenizer=tok;ready=true
                } catch(error:Throwable) {
                    try {dec?.close()} finally {
                        try {enc?.close()} finally {tok.close()}
                    }
                    throw error
                }'''
assert s.count(old)==1
s=s.replace(old,new)
old='''                        @Suppress("UNCHECKED_CAST")
                        val hidden=encoded[0].value as Array<Array<FloatArray>>
                        OnnxTensor.createTensor(env,hidden).use { hiddenTensor ->'''
new='''                        // The encoder result owns this tensor until its use block exits.
                        // Pass it directly to the decoder instead of copying it through Java arrays.
                        val hiddenTensor=encoded[0] as OnnxTensor
                        run {'''
assert s.count(old)==1
s=s.replace(old,new)
old='''                decoder?.close()
                encoder?.close()
                tokenizer?.close()'''
new='''                try {decoder?.close()} finally {
                    decoder=null
                    try {encoder?.close()} finally {
                        encoder=null
                        try {tokenizer?.close()} finally {
                            tokenizer=null
                            environment=null
                        }
                    }
                }'''
assert s.count(old)==1
p.write_text(s.replace(old,new))
