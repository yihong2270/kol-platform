# The models that read ICs and compare faces

All of them may be used by a company, free, on its own server. Nothing in them was trained by us or on anybody's IC.

| File | What it does | Where it's from | Licence | Changed |
| --- | --- | --- | --- | --- |
| `face_find.onnx` | Finds faces | YuNet, `face_detection_yunet_2023mar.onnx` from OpenCV Zoo (Shiqi Yu, SUSTech) | MIT | as it came |
| `face_sface.onnx` | Whose face it is, first opinion | SFace, `face_recognition_sface_2021dec.onnx` from OpenCV Zoo | Apache-2.0 | unused parts taken out, same answers (`design/identity/tidy.py`) |
| `face_intel.onnx` | Whose face it is, second opinion | `face-reidentification-retail-0095` from Intel's Open Model Zoo | Apache-2.0 | turned into ONNX (`design/identity/intel_to_onnx.py`), answers within 0.005 of the original |
| `trick_near.onnx, trick_wide.onnx` | Whether it's a person or a picture of one | MiniFASNetV2 and MiniFASNetV1SE from Silent-Face-Anti-Spoofing (Minivision) | Apache-2.0 | turned into ONNX, every layer compared with the original weights |
| `text_find.onnx, text_read.onnx` | Reads the card | PP-OCRv6 small from PaddleOCR (Baidu), by way of rapidocr 3.10.1 | Apache-2.0 | as they came |
| `../../static/lib/vision/face_landmarker.task` | Which way a face looks | MediaPipe Face Landmarker (Google), float16, version 1 | Apache-2.0 | as it came. The page and the server use the same one |

`design/identity/measure.py` says how good they are together. The full licence texts are in `LICENSES.txt`.

## Checksums (SHA-256)

```
8f2383e4dd3cfbb4553ea8718107fc0423210dc964f9f4280604804ed2552fa4  face_find.onnx
ae6a6ac44d2bdc87924e75fb23d8212430dd24f037f5e035c21deff99afc8b61  face_sface.onnx
2d62f30ecfc6f1b9f19519748643d01b24fecc5056f6765eeed262025b1156f7  face_intel.onnx
b32929adc2d9c34b9486f8c4c7bc97c1b69bc0ea9befefc380e4faae4e463907  trick_near.onnx
ebab7f90c7833fbccd46d3a555410e78d969db5438e169b6524be444862b3676  trick_wide.onnx
090f04abcd9d9a7498bc4ebf677e4cb9bdce1fe4197ddb7e529f1ef44e1ff94f  text_find.onnx
6f327246b50388f3c176ae304bd95767ea6dc0c9ae92153ef8cbe210b3c14884  text_read.onnx
64184e229b263107bc2b804c6625db1341ff2bb731874b0bcc2fe6544e0bc9ff  ../../static/lib/vision/face_landmarker.task
```
