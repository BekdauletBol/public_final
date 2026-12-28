"""Same-session check of YOLOv8n CPU latency: varied photos (Table I style) vs the two replay frames of the scheduling experiment."""
import glob, json, os, time, numpy as np, cv2, torch
from ultralytics import YOLO
BENCH = os.environ.get("BENCH_ROOT", os.path.dirname(os.path.abspath(__file__)))
torch.set_num_threads(2)
D = f"{BENCH}/data/coco128/images/train2017/"
q = lambda im: cv2.imdecode(cv2.imencode(".jpg", im, [cv2.IMWRITE_JPEG_QUALITY, 65])[1], 1)
var = [q(cv2.imread(p)) for p in sorted(glob.glob(D + "*.jpg"))]
rep = [cv2.imread(D + "000000000009.jpg"), cv2.imread(D + "000000000532.jpg")]
m = YOLO(f"{BENCH}/w/yolov8n.pt")
def one(im):
    t = time.perf_counter(); m.predict(im, imgsz=640, conf=0.30, classes=[0], device="cpu", verbose=False); return (time.perf_counter() - t) * 1000
def area(im):
    h, w = im.shape[:2]; s = 640 / max(h, w); return float(np.ceil(round(h * s) / 32) * np.ceil(round(w * s) / 32) * 1024)
for im in var[:20]: one(im)
B = []
for b in range(8):
    v = [one(im) for im in var]; r = [one(rep[i // 20 % 2]) for i in range(128)]
    B.append(dict(var=v, rep=r)); print(b, round(np.median(v), 1), round(np.median(r), 1), flush=True)
A = [area(im) for im in var]
print("mean input area var/rep", np.mean(A), [area(x) for x in rep], [x.shape for x in rep])
V = np.median([b["var"] for b in B], 0); print("corr lat~area", np.corrcoef(V, A)[0, 1])
json.dump(dict(blocks=B, area=A, cpu=open("/proc/cpuinfo").read().split("model name")[1].split("\n")[0].strip(": \t"), torch=torch.__version__), open(f"{BENCH}/results/latency_session_check.json", "w"))
