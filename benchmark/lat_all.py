import os
BENCH = os.environ.get("BENCH_ROOT", os.path.dirname(os.path.abspath(__file__)))
import os
"""CPU latency for all 9 models under one protocol: 300 JPEG q=65 frames (val600), 20 warm-up, 2 threads, 640 px."""
import glob, json, time, numpy as np, cv2, torch
from ultralytics import YOLO
from ultralytics.utils.torch_utils import get_flops
torch.set_num_threads(2)
M = ["yolov5nu", "yolov8n", "yolov9t", "yolov10n", "yolo11n", "yolo12n", "yolo26n", "yolo11n-pose", "yolo26n-pose"]
imgs = [cv2.imread(p) for p in sorted(glob.glob(f"{BENCH}/cond_val600/jpeg65/*.png"))[:300]]
out = {}
for m in M:
    model = YOLO(f"{BENCH}/w/{m}.pt")
    params = sum(p.numel() for p in model.model.parameters()); gfl = get_flops(model.model, 640)
    for i in range(20): model.predict(imgs[i], imgsz=640, conf=0.30, classes=[0], device="cpu", verbose=False)
    t = []
    for im in imgs:
        t0 = time.perf_counter(); model.predict(im, imgsz=640, conf=0.30, classes=[0], device="cpu", verbose=False); t.append((time.perf_counter() - t0) * 1000)
    out[m] = dict(lat_ms=t, params=int(params), gflops=float(gfl)); print(m, round(np.median(t), 1), round(np.percentile(t, 95), 1), flush=True)
out["_meta"] = dict(cpu=open("/proc/cpuinfo").read().split("model name")[1].split("\n")[0].strip(": \t"), threads=2, torch=torch.__version__)
json.dump(out, open(f"{BENCH}/latency_val600.json", "w"))
