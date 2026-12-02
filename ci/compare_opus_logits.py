from pathlib import Path
import sys, json, time
import numpy as np
import onnxruntime as ort
import sentencepiece as spm

assets, output = map(Path, sys.argv[1:])
vocab = json.loads((assets/'vocab.json').read_text())
tokenizer = spm.SentencePieceProcessor(model_file=str(assets/'source.spm'))
options = ort.SessionOptions()
options.intra_op_num_threads = 2
options.inter_op_num_threads = 1
providers = ['CPUExecutionProvider']
encoder = ort.InferenceSession(str(assets/'encoder_model_quantized.onnx'),options,providers=providers)
original = ort.InferenceSession(str(assets/'decoder_model_quantized.onnx'),options,providers=providers)
optimized = ort.InferenceSession(str(output),options,providers=providers)
sentences = [
    'Where did I leave my notebook?', 'Here?', 'Anywhere you like.',
    'I have been a fool.',
    'Two students stayed behind after class because they wanted to ask a question.',
    'The school arranged a series of meetings so the students could come to terms with what happened.',
]
samples = 0
times = [0.0, 0.0]
for sentence in sentences:
    ids = [vocab['>>ara<<']] + [vocab.get(piece,vocab['<unk>']) for piece in tokenizer.encode(sentence,out_type=str)] + [vocab['</s>']]
    input_ids = np.array([ids],dtype=np.int64)
    mask = np.ones_like(input_ids)
    hidden = encoder.run(None,{'input_ids':input_ids,'attention_mask':mask})[0]
    prefix = [62801]
    # Compare greedy decoding for a bounded prefix. The separate OPUS smoke
    # and Android tests exercise translation completion.
    for _ in range(32):
        inputs = {'input_ids':np.array([prefix],dtype=np.int64),
                  'encoder_attention_mask':mask,'encoder_hidden_states':hidden}
        logits = []
        for index, session in enumerate((original,optimized)):
            before = time.perf_counter()
            prediction = session.run(['logits'], inputs)[0]
            times[index] += time.perf_counter()-before
            if index == 1:
                assert prediction.shape == (1,1,62802), prediction.shape
            logits.append(prediction[0,-1])
        # Small FP32 kernel differences are allowed; the emitted token must match.
        np.testing.assert_allclose(*logits,rtol=1e-5,atol=1e-5)
        expected, actual = [int(x.argmax()) for x in logits]
        assert actual == expected
        samples += 1
        if actual == vocab['</s>']:
            break
        prefix.append(actual)
    print(f'Matching steps so far: {samples}',flush=True)
print(f"{len(sentences)} inputs, {samples} matching decoder steps; original={times[0]:.3f}s optimized={times[1]:.3f}s")
