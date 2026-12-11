#!/usr/bin/env python3
"""Make the fixed-shape encoder baton's GPU server runs as a CUDA graph (once, ~1 min, writes next to the model):
    fix-encoder.py <model folder> [frames=600]      -> <model folder>/encoder-fixed-<frames>.onnx (shares encoder-model.onnx.data)

Why: onnxruntime's CUDA provider launches the Parakeet encoder's ~8000 nodes one by one from the CPU: ~54 ms for ANY audio
length (launch-bound; the GPU idles), and every extra ms of CPU contention adds to it. With every dimension fixed, ORT folds the
shape arithmetic and the whole graph can be captured once and replayed as ONE launch (enable_cuda_graph): ~15 ms (fp32).
One node stood in the way: Tile on a BOOL tensor has no CUDA kernel (it kept the graph off the GPU), so it is wrapped in
Cast bool->float32 -> Tile -> Cast float32->bool."""
import sys, os
import onnx
from onnx import helper, TensorProto

d = sys.argv[1]
T = int(sys.argv[2]) if len(sys.argv) > 2 else 600
m = onnx.load(os.path.join(d, "encoder-model.onnx"), load_external_data=False)   # the weights stay in the .data file


def dims(vi, vals):
    for dim, v in zip(vi.type.tensor_type.shape.dim, vals):
        dim.ClearField("dim_param")
        dim.dim_value = v


for i in m.graph.input:
    dims(i, [1, 128, T] if i.name == "audio_signal" else [1])
for o in m.graph.output:
    o.type.tensor_type.shape.ClearField("dim")           # ORT infers them
nodes = list(m.graph.node)
for k, n in enumerate(nodes):
    if n.op_type == "Tile":
        x, y = n.input[0], n.output[0]
        c1 = helper.make_node("Cast", [x], [x + "_f"], to=TensorProto.FLOAT, name=n.name + "_in")
        n.input[0], n.output[0] = x + "_f", y + "_f"
        c2 = helper.make_node("Cast", [y + "_f"], [y], to=TensorProto.BOOL, name=n.name + "_out")
        nodes[k:k + 1] = [c1, n, c2]
        break
del m.graph.node[:]
m.graph.node.extend(nodes)
onnx.save(m, os.path.join(d, f"encoder-fixed-{T}.onnx"))
print("ok", T)
