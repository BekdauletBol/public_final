import os
BENCH = os.environ.get("BENCH_ROOT", os.path.dirname(os.path.abspath(__file__)))
import os
"""Scalability experiment (feedback item 5): FIFO vs per-camera latest-frame mailbox, 1/3/5 simulated cameras.
Uses the unmodified public.safe Scheduler, ZonePolygon and ZoneStateMachine; real YOLO inference on CPU.
Each simulated camera replays a scripted scene at FPS: EMPTY_S seconds of an empty street, then OCC_S seconds of a
frame with a pedestrian inside the zone, repeated. Ground-truth entry time = capture time of the first occupied frame.
"""
import sys, time, threading, json, itertools, argparse
import numpy as np, cv2, torch
sys.path.insert(0, f"{BENCH}/../backend")
from publicsafe.core.mailbox import Scheduler
from publicsafe.core.models import Frame, Detection
from publicsafe.core.rules import ZonePolygon, RuleId
from publicsafe.core.state_machine import ZoneStateMachine
from ultralytics import YOLO

ap = argparse.ArgumentParser()
ap.add_argument("--model", default="yolov8n"); ap.add_argument("--fps", type=float, default=10)
ap.add_argument("--dur", type=float, default=60); ap.add_argument("--reps", type=int, default=3)
ap.add_argument("--cams", default="1,3,5"); ap.add_argument("--strategies", default="fifo,latest"); ap.add_argument("--out", default=f"{BENCH}/scal.json")
A = ap.parse_args()
torch.set_num_threads(2)
D = f"{BENCH}/data/coco128/images/train2017/"
OCC = open(D + "000000000532.jpg", "rb").read()
ZONE = [(95 / 640, 300 / 480), (330 / 640, 290 / 480), (345 / 640, 352 / 480), (80 / 640, 380 / 480)]
EMPTY_S, OCC_S = 4.0, 4.0
model = YOLO(f"{BENCH}/w/{A.model}.pt")


def detect(jpeg):
    img = cv2.imdecode(np.frombuffer(jpeg, np.uint8), cv2.IMREAD_COLOR)
    r = model.predict(img, imgsz=640, conf=0.30, classes=[0], device="cpu", verbose=False)[0]
    return img.shape[:2], [Detection(tuple(map(float, b)), float(c)) for b, c in zip(r.boxes.xyxy.numpy(), r.boxes.conf.numpy())]


def pick_empty():
    import glob
    for p in sorted(glob.glob(D + "*.jpg")):
        jb = open(p, "rb").read(); (h, w), dets = detect(jb)
        if not dets: return p, jb
EMPTY_PATH, EMPTY = pick_empty()
(h, w), d = detect(OCC); Z = ZonePolygon(ZONE, w, h)
assert sum(Z.rules_for(x)[RuleId.THREE_POINT_ANY] for x in d) >= 1, "occupied frame must be inside zone"


def run(strategy, ncam, seed):
    sch = Scheduler(strategy); stop = threading.Event(); t0 = time.monotonic() + 0.5
    produced = {c: 0 for c in range(ncam)}; onsets = {c: [] for c in range(ncam)}
    rng = np.random.default_rng(seed)
    phase = {c: rng.uniform(0, EMPTY_S + OCC_S) for c in range(ncam)}  # cameras not in lock-step

    def producer(c):
        seq = 0; period = 1.0 / A.fps; nxt = t0; prev_occ = None
        while not stop.is_set():
            now = time.monotonic()
            if now < nxt: time.sleep(nxt - now); continue
            tt = (now - t0 + phase[c]) % (EMPTY_S + OCC_S); occ = tt >= EMPTY_S
            if occ and prev_occ is False: onsets[c].append(now * 1000)
            prev_occ = occ
            sch.put(Frame(camera_id=str(c), seq=seq, t_phone_ms=now * 1000, t_server_recv_ms=now * 1000, w=w, h=h,
                          jpeg=OCC if occ else EMPTY))
            produced[c] += 1; seq += 1; nxt += period

    frames_log = []
    sm = {c: ZoneStateMachine() for c in range(ncam)}; lat = []; proc = {c: 0 for c in range(ncam)}; alerts = {c: [] for c in range(ncam)}
    ths = [threading.Thread(target=producer, args=(c,), daemon=True) for c in range(ncam)]
    [t.start() for t in ths]
    end = t0 + A.dur
    while time.monotonic() < end:
        f = sch.next(timeout=0.1)
        if f is None: continue
        _, dets = detect(f.jpeg)
        cnt = sum(Z.rules_for(x)[RuleId.THREE_POINT_ANY] for x in dets)
        done = time.monotonic() * 1000
        c = int(f.camera_id); lat.append(done - f.t_phone_ms); proc[c] += 1
        frames_log.append((f.t_phone_ms, done))
        for ev in sm[c].step(cnt, f.t_phone_ms):
            if ev.type == "zone_entered": alerts[c].append((f.t_phone_ms, done))
    stop.set(); [t.join() for t in ths]
    backlog = sch.backlog()
    dropped = sum(sch.dropped_replaced(str(c)) for c in range(ncam)) if strategy == "latest" else 0
    # time-to-alert: an alert belongs to the episode in which its triggering frame was CAPTURED
    # (FIFO alerts can arrive long after the scene changed). Episodes whose frames were still
    # queued when the run ended are "unresolved"; episodes fully processed without an alert are "missed".
    tta, missed, unresolved, nent = [], 0, 0, 0
    last_cap = max((x[0] for x in frames_log), default=0)
    for c in range(ncam):
        on = onsets[c]
        for i, o in enumerate(on):
            end_ep = on[i + 1] - (EMPTY_S * 1000) if i + 1 < len(on) else o + OCC_S * 1000  # end of occupied part
            if end_ep > end * 1000: continue  # episode not complete within the run
            nent += 1
            a = [d for cap, d in alerts[c] if o <= cap < o + (EMPTY_S + OCC_S) * 1000]
            if a: tta.append(a[0] - o)
            elif last_cap < end_ep: unresolved += 1
            else: missed += 1
    P = sum(produced.values()); Pr = sum(proc.values())
    return dict(strategy=strategy, ncam=ncam, seed=seed, produced=P, processed=Pr, dropped=dropped, backlog_end=backlog,
                drop_frac=(P - Pr) / P, fps_proc=Pr / A.dur, lat=lat, tta=tta, entries=nent, missed=missed, unresolved=unresolved, frames=frames_log)


res = []
for ncam, strategy, rep in itertools.product([int(x) for x in A.cams.split(",")], A.strategies.split(","), range(A.reps)):
    r = run(strategy, ncam, rep); res.append(r)
    L = np.array(r["lat"]); T = np.array(r["tta"]) if r["tta"] else np.array([np.nan])
    print(f"{strategy:6s} cams={ncam} rep={rep} fps={r['fps_proc']:.1f} drop={r['drop_frac']:.2f} backlog={r['backlog_end']} "
          f"lat med={np.median(L):.0f} p95={np.percentile(L,95):.0f} p99={np.percentile(L,99):.0f} "
          f"TTA med={np.nanmedian(T):.0f} entries={r['entries']} missed={r['missed']} unresolved={r['unresolved']}", flush=True)
json.dump(dict(meta=dict(model=A.model, fps=A.fps, dur=A.dur, empty=EMPTY_PATH, occ="000000000532.jpg",
                         empty_s=EMPTY_S, occ_s=OCC_S, rule="three_point_any", enter_frames=3, exit_frames=5,
                         threads=2, cpu=open('/proc/cpuinfo').read().split('model name')[1].split('\n')[0].strip(': ')),
               runs=res), open(A.out, "w"))
