"""Interleaved CPU latency check: 9 models, 6 blocks, random model order per block, 128 COCO128 photos (JPEG q=65), 640 px, 2 threads."""
import glob, json, os, time, numpy as np, cv2, torch
from ultralytics import YOLO
BENCH = os.environ.get("BENCH_ROOT", os.path.dirname(os.path.abspath(__file__)))
torch.set_num_threads(2)
M = ["yolov5nu", "yolov8n", "yolov9t", "yolov10n", "yolo11n", "yolo12n", "yolo26n", "yolo11n-pose", "yolo26n-pose"]
q = lambda im: cv2.imdecode(cv2.imencode(".jpg", im, [cv2.IMWRITE_JPEG_QUALITY, 65])[1], 1)
imgs = [q(cv2.imread(p)) for p in sorted(glob.glob(f"{BENCH}/data/coco128/images/train2017/*.jpg"))]
P = {m: YOLO(f"{BENCH}/w/{m}.pt") for m in M}
def one(m, im):
    t = time.perf_counter(); P[m].predict(im, imgsz=640, conf=0.30, classes=[0], device="cpu", verbose=False); return (time.perf_counter() - t) * 1000
for m in M:
    for im in imgs[:20]: one(m, im)
rng = np.random.default_rng(2027); R = {m: [] for m in M}; order = []
for b in range(6):
    o = [M[i] for i in rng.permutation(len(M))]; order.append(o)
    for m in o:
        for im in imgs[:3]: one(m, im)
        R[m].append([one(m, im) for im in imgs])
    print(b, {m: round(float(np.median(R[m][-1])), 1) for m in M}, flush=True)
json.dump(dict(lat_ms=R, order=order, cpu=open("/proc/cpuinfo").read().split("model name")[1].split("\n")[0].strip(": \t"), torch=torch.__version__), open(f"{BENCH}/results/latency_interleaved.json", "w"))
ref = np.concatenate(R["yolov8n"])
for m in M: x = np.concatenate(R[m]); print(f"{m:14s} med {np.median(x):6.1f} p95 {np.percentile(x,95):6.1f} vs v8n {100*(np.median(x)/np.median(ref)-1):+.1f}%  blocks", [f"{100*(np.median(a)/np.median(b)-1):+.0f}" for a,b in zip(R[m],R['yolov8n'])])
