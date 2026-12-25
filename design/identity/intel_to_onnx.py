"""Intel's face-reidentification-retail-0095 (Open Model Zoo, Apache-2.0) as an ONNX file, so one runtime reads every model.

    python3 intel_to_onnx.py face-reidentification-retail-0095.xml out.onnx

The two files (.xml, .bin) are listed with their SHA-384 in models/intel/face-reidentification-retail-0095/model.yml of
github.com/openvinotoolkit/open_model_zoo. This checks them first.
"""
import hashlib
import sys
import xml.etree.ElementTree as ET

import numpy as np
import onnx
from onnx import TensorProto, helper, numpy_helper

KNOWN = {"xml": "d5adadadf98f45459bf740b0d5cb425b029ef81133280d3b4f9d0ba0d565b8e21b834c3d030448b8926d849340a8ca7a",
         "bin": "953bb75f16d4e7faa0a19700871e6107726cb83e0e062215a841848335694a1e274c61efacab81b4d240d935fe30efda"}
SIMPLE = {"Add": "Add", "Multiply": "Mul", "PReLU": "PRelu", "Sigmoid": "Sigmoid"}


def ints(node, key):
    return [int(v) for v in node.get(key).split(",")]


def main(path, out):
    for end in KNOWN:
        if hashlib.sha384(open(path[:-3] + end, "rb").read()).hexdigest() != KNOWN[end]:
            raise SystemExit(f"The .{end} isn't Intel's file.")
    root, raw = ET.parse(path).getroot(), open(path[:-3] + "bin", "rb").read()
    comes = {(e.get("to-layer"), e.get("to-port")): (e.get("from-layer"), e.get("from-port")) for e in root.find("edges")}
    nodes, consts, name = [], {}, {}
    for layer in root.find("layers"):  # already in the order they run
        key, kind, data = layer.get("id"), layer.get("type"), layer.find("data")
        inputs = [name[comes[key, p.get("id")][0]] for p in (layer.find("input") if layer.find("input") is not None else [])]
        name[key] = f"t{key}"
        if kind == "Parameter":
            name[key] = "face"
        elif kind == "Const":
            shape, at, size = [int(v) for v in data.get("shape").split(",") if v.strip()], int(data.get("offset")), int(data.get("size"))
            consts[name[key]] = np.frombuffer(raw[at:at + size], {"f32": np.float32, "i64": np.int64}[data.get("element_type")]).reshape(shape)
        elif kind in ("Convolution", "GroupConvolution"):
            groups = 1
            if kind == "GroupConvolution":  # [groups, out, in, h, w] becomes [groups * out, in, h, w]
                w = consts[inputs[1]]
                groups, consts[inputs[1]] = w.shape[0], w.reshape(-1, *w.shape[2:])
            nodes.append(helper.make_node("Conv", inputs, [name[key]], strides=ints(data, "strides"), dilations=ints(data, "dilations"), group=groups,
                                          pads=ints(data, "pads_begin") + ints(data, "pads_end")))
        elif kind == "AvgPool":
            nodes.append(helper.make_node("AveragePool", inputs, [name[key]], kernel_shape=ints(data, "kernel"), strides=ints(data, "strides"),
                                          pads=ints(data, "pads_begin") + ints(data, "pads_end")))
        elif kind in SIMPLE:
            if kind == "PReLU" and consts[inputs[1]].ndim == 1:  # one slope for each channel
                consts[inputs[1]] = consts[inputs[1]].reshape(-1, 1, 1)
            nodes.append(helper.make_node(SIMPLE[kind], inputs, [name[key]]))
        elif kind == "Result":
            nodes.append(helper.make_node("Flatten", inputs, ["mark"]))
        else:
            raise SystemExit(f"No rule for {kind}")
    used = {i for n in nodes for i in n.input}
    graph = helper.make_graph(nodes, "face-reidentification-retail-0095", [helper.make_tensor_value_info("face", TensorProto.FLOAT, [1, 3, 128, 128])],
                              [helper.make_tensor_value_info("mark", TensorProto.FLOAT, [1, 256])], [numpy_helper.from_array(v.copy(), k) for k, v in consts.items() if k in used])
    model = helper.make_model(graph, opset_imports=[helper.make_opsetid("", 13)], producer_name="InstaKOL, from Intel's Open Model Zoo")
    model.ir_version = 8
    onnx.checker.check_model(model)
    onnx.save(model, out)


if __name__ == "__main__":
    main(*sys.argv[1:3])
