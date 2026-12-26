"""Build image conditions and cache predictions for a dataset (coco128 pilot or val600 independent test)."""
import os
BENCH = os.environ.get("BENCH_ROOT", os.path.dirname(os.path.abspath(__file__)))
import os, sys, json, glob, argparse
import numpy as np, cv2, torch
from ultralytics import YOLO
sys.path.insert(0, os.path.dirname(__file__))
from run_bench import degrade, CONDS, MODELS

ROOT = BENCH
POSE = ["yolo11n-pose", "yolo26n-pose"]
torch.set_num_threads(2)


def source_images(setname):
    if setname == "coco128":
        return sorted(glob.glob(f"{ROOT}/data/coco128/images/train2017/*.jpg"))
    sel = json.load(open(f"{ROOT}/val_selection.json"))
    return [f"{ROOT}/data/val2017/{k}.jpg" for k in sel["pos"] + sel["neg"]]


def build(setname):
    for c in CONDS:
        d = f"{ROOT}/cond_{setname}/{c}"; os.makedirs(d, exist_ok=True)
        rng = np.random.default_rng(42)
        for p in source_images(setname):
            out = f"{d}/{os.path.basename(p)[:-4]}.png"
            img = cv2.imread(p)
            o = degrade(img, c, rng)  # rng advanced identically for every image order
            if not os.path.exists(out): cv2.imwrite(out, o)


def predict(setname, models, pose=False):
    od = f"{ROOT}/preds_{setname}"; os.makedirs(od, exist_ok=True)
    for m in models:
        model = YOLO(f"{ROOT}/w/{m}.pt")
        for c in CONDS:
            fn = f"{od}/{m}__{c}.json"
            if os.path.exists(fn): continue
            res = {}
            for p in sorted(glob.glob(f"{ROOT}/cond_{setname}/{c}/*.png")):
                r = model.predict(p, imgsz=640, conf=0.30 if pose else 0.001, iou=0.7, classes=[0],
                                  device="cpu", verbose=False, max_det=300)[0]
                e = {"xyxy": r.boxes.xyxy.numpy().round(2).tolist(), "conf": r.boxes.conf.numpy().round(5).tolist(),
                     "hw": list(r.orig_shape)}
                if pose:
                    e["kpt"] = r.keypoints.data.numpy()[:, 15:17, :].round(3).tolist()  # ankles (x, y, conf)
                res[os.path.basename(p)[:-4]] = e
            json.dump(res, open(fn, "w")); print("done", setname, m, c, flush=True)


if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("set"); ap.add_argument("stage")
    a = ap.parse_args()
    if a.stage == "build": build(a.set)
    if a.stage == "det": predict(a.set, MODELS)
    if a.stage == "pose": predict(a.set, POSE, pose=True)
