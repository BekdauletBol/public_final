"""Benchmark of YOLO nano detectors for the public.safe pedestrian danger-zone pipeline.
Stage 1: build degraded copies of COCO128 (person class).
Stage 2: run every model on every condition (conf=0.001), cache raw person detections.
Stage 3: latency benchmark on CPU.
"""
import os
BENCH = os.environ.get("BENCH_ROOT", os.path.dirname(os.path.abspath(__file__)))
import os, sys, json, time, glob, random
import numpy as np, cv2, torch
from ultralytics import YOLO

ROOT = BENCH
SRC = f"{ROOT}/data/coco128/images/train2017"
LBL = f"{ROOT}/data/coco128/labels/train2017"
COND_DIR = f"{ROOT}/cond"
MODELS = ["yolov5nu", "yolov8n", "yolov9t", "yolov10n", "yolo11n", "yolo12n", "yolo26n"]
CONDS = ["clean", "jpeg65", "lowlight", "motionblur"]
torch.set_num_threads(2)


def degrade(img, cond, rng):
    if cond == "clean":
        return img
    if cond == "jpeg65":  # smartphone stream: 720p upscale-equivalent, JPEG q=65 as in public.safe
        ok, buf = cv2.imencode(".jpg", img, [cv2.IMWRITE_JPEG_QUALITY, 65])
        return cv2.imdecode(buf, cv2.IMREAD_COLOR)
    if cond == "lowlight":  # night: gamma darkening + sensor noise, then stream JPEG
        f = img.astype(np.float32) / 255.0
        f = 0.35 * np.power(f, 1.8)
        f = f + rng.normal(0, 0.03, f.shape)
        out = np.clip(f * 255, 0, 255).astype(np.uint8)
        ok, buf = cv2.imencode(".jpg", out, [cv2.IMWRITE_JPEG_QUALITY, 65])
        return cv2.imdecode(buf, cv2.IMREAD_COLOR)
    if cond == "motionblur":  # walking pedestrian / hand-held phone: 9-px linear kernel
        k = np.zeros((9, 9), np.float32)
        k[4, :] = 1.0 / 9
        ang = rng.uniform(0, 180)
        M = cv2.getRotationMatrix2D((4, 4), ang, 1.0)
        k = cv2.warpAffine(k, M, (9, 9)); k /= k.sum()
        out = cv2.filter2D(img, -1, k)
        ok, buf = cv2.imencode(".jpg", out, [cv2.IMWRITE_JPEG_QUALITY, 65])
        return cv2.imdecode(buf, cv2.IMREAD_COLOR)


def build_conditions():
    for c in CONDS:
        d = f"{COND_DIR}/{c}"
        os.makedirs(d, exist_ok=True)
        rng = np.random.default_rng(42)
        for p in sorted(glob.glob(f"{SRC}/*.jpg")):
            out = f"{d}/{os.path.basename(p).replace('.jpg', '.png')}"
            if os.path.exists(out):
                continue
            cv2.imwrite(out, degrade(cv2.imread(p), c, rng))


def run_predictions():
    os.makedirs(f"{ROOT}/preds", exist_ok=True)
    for m in MODELS:
        model = YOLO(f"{ROOT}/w/{m}.pt")
        for c in CONDS:
            fn = f"{ROOT}/preds/{m}__{c}.json"
            if os.path.exists(fn):
                continue
            res = {}
            for p in sorted(glob.glob(f"{COND_DIR}/{c}/*.png")):
                r = model.predict(p, imgsz=640, conf=0.001, iou=0.7, classes=[0],
                                  device="cpu", verbose=False, max_det=300)[0]
                b = r.boxes
                res[os.path.basename(p)[:-4]] = {
                    "xyxy": b.xyxy.numpy().round(2).tolist(),
                    "conf": b.conf.numpy().round(5).tolist(),
                    "hw": list(r.orig_shape)}
            json.dump(res, open(fn, "w"))
            print("done", m, c, flush=True)


def run_latency(n=300, warm=20):
    out = {}
    imgs = [cv2.imread(p) for p in sorted(glob.glob(f"{COND_DIR}/jpeg65/*.png"))]
    for m in MODELS:
        model = YOLO(f"{ROOT}/w/{m}.pt")
        from ultralytics.utils.torch_utils import get_flops
        params = sum(p.numel() for p in model.model.parameters()); gfl = get_flops(model.model, 640)
        for i in range(warm):
            model.predict(imgs[i % len(imgs)], imgsz=640, conf=0.30, classes=[0], device="cpu", verbose=False)
        t = []
        for i in range(n):
            im = imgs[i % len(imgs)]
            t0 = time.perf_counter()
            model.predict(im, imgsz=640, conf=0.30, classes=[0], device="cpu", verbose=False)
            t.append((time.perf_counter() - t0) * 1000)
        out[m] = {"lat_ms": t, "params": int(params), "gflops": float(gfl)}
        print(m, np.median(t), flush=True)
    json.dump(out, open(f"{ROOT}/latency.json", "w"))


if __name__ == "__main__":
    stage = sys.argv[1]
    if stage == "build": build_conditions()
    if stage == "pred": run_predictions()
    if stage == "lat": run_latency()
