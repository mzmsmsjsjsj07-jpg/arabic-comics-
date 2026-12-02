"""Avoid projecting tokens which the greedy OPUS decoder will never read."""
from pathlib import Path
import sys
import onnx
from onnx import TensorProto, helper

original, output = map(Path, sys.argv[1:])
model = onnx.load(original)
graph = model.graph
terminal, = [x for x in graph.output if x.name == 'logits']
producers = {name: node for node in graph.node for name in node.output}
bias = producers['logits']
scale = producers[bias.input[0]]
cast = producers[scale.input[0]]
projection = producers[cast.input[0]]
if (bias.op_type, scale.op_type, cast.op_type, projection.op_type) != (
    'Add', 'Mul', 'Cast', 'MatMulInteger',
):
    raise ValueError('Unexpected OPUS output projection structure')
quantized = projection.input[0]
if producers[quantized].op_type != 'DynamicQuantizeLinear':
    raise ValueError('Expected the full sequence to be quantized before selection')
index, = [i for i, node in enumerate(graph.node) if projection.output[0] in node.output]
selection = helper.make_tensor('cr_last_position', TensorProto.INT64, [1], [-1])
graph.initializer.append(selection)
graph.node.insert(index, helper.make_node('Gather', [quantized, selection.name],
                                          ['cr_last_quantized_hidden'], axis=1,
                                          name='cr_last_decoder_position'))
graph.node[index+1].input[0] = 'cr_last_quantized_hidden'
terminal.type.tensor_type.shape.dim[1].dim_value = 1
optimized = onnx.utils.Extractor(model).extract_model(
    [value.name for value in graph.input], ['logits'])
onnx.checker.check_model(optimized)
onnx.save(optimized, output)
