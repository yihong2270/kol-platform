"""SFace from the OpenCV Zoo lists every weight as an input too, so ONNX Runtime can't prepare it and says so a hundred times. This takes them off the list.

    python3 tidy.py face_recognition_sface_2021dec.onnx out.onnx
"""
import hashlib
import sys

import onnx

KNOWN = "0ba9fbfa01b5270c96627c4ef784da859931e02f04419c829e83484087c34e79"


def main(path, out):
    if hashlib.sha256(open(path, "rb").read()).hexdigest() != KNOWN:
        raise SystemExit("That isn't the OpenCV Zoo's file.")
    model = onnx.load(path)
    weights = {i.name for i in model.graph.initializer}
    keep = [i for i in model.graph.input if i.name not in weights]
    del model.graph.input[:]
    model.graph.input.extend(keep)
    onnx.save(model, out)


if __name__ == "__main__":
    main(*sys.argv[1:3])
