# CR neural balloon engine — phase 1
Candidate: letmutex/bubble-pop, Apache-2.0, pinned revision 4d061822eb75994f8d9cc9c610d518654a8e4df0.
Use web-demo/assets/model.onnx (float32 I/O, NHWC), not the FP16 I/O export. Input letterboxed grayscale normalized (gray-0.449)/0.226, 768x1024; output mask, boundary, confidence logits.
Local evaluation:
pip install numpy opencv-python pillow onnxruntime
Download pinned model from https://raw.githubusercontent.com/letmutex/bubble-pop/4d061822eb75994f8d9cc9c610d518654a8e4df0/web-demo/assets/model.onnx
python ci/neural_balloon_eval.py --model model.onnx --cbz "Issue #11.cbz" --output detections.json
This initial evaluator uses experimental watershed thresholds; detections are NOT accuracy metrics. Requires manually annotated bubble instances to measure recall, precision, split/merge errors. No comic pages committed or uploaded. Android integration is not yet implemented. Local runtime currently cannot resolve GitHub and lacks ONNX Runtime; no inference result claimed.
