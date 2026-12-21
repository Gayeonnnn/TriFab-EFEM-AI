"""STEP export worker: a separate Python process that owns OpenCascade.

Reading and writing the big team STEP files keeps OCP busy for minutes and holds the GIL, so when it ran
inside the web server the screen could not even load while a STEP was being made. The server now only
sends jobs to this process and shows the progress events it sends back. The worker keeps the team STEPs
in memory between jobs (2nd export onward skips the reading) and reads them in the background at start-up
until the first job arrives.
"""
import json, os, time, traceback

TIMING_DEFAULT = {"layout": 2, "read_housing": 40, "read_atm": 45, "read_lpm": 50, "read_foup": 8,
                  "read_aligner": 12, "read_ffu": 20, "read_issg": 120, "housing": 18, "place": 7,
                  "save": 60, "save_issg": 150, "save_part": 10}
READ_LABEL = {"housing": "EFEM 하우징", "atm": "ATM 로봇", "lpm": "LPM", "foup": "FOUP",
              "aligner": "얼라이너", "ffu": "FFU", "issg": "ISSG 클러스터"}
KEYS = ["housing", "atm", "lpm", "foup", "aligner", "ffu"]


def _load_timing(path):
    t = dict(TIMING_DEFAULT)
    try:
        with open(path, encoding="utf-8") as f:
            t.update(json.load(f))
    except Exception:
        pass
    return t


def _save_timing(path, stages):
    t = _load_timing(path)
    for st in stages:
        if st.get("end") and st.get("start") and not st.get("skip"):
            d = st["end"] - st["start"]
            t[st["key"]] = round(0.5 * t[st["key"]] + 0.5 * d, 1) if st["key"] in t else round(d, 1)
    try:
        with open(path, "w", encoding="utf-8") as f:
            json.dump(t, f, indent=1)
    except Exception:
        pass


def worker_main(req_q, ev_q, out_dir):
    from engine import layout as L, step_builder
    timing_json = os.path.join(out_dir, "step_timing.json")
    ev_q.put(("ready", None, {"pid": os.getpid()}))
    # read the team STEPs while nobody is waiting; stop as soon as a job comes in
    for k in KEYS:
        if not req_q.empty():
            break
        try:
            t = time.time()
            step_builder.load(k, lambda m: None)
            ev_q.put(("preload", None, {"key": k, "s": round(time.time() - t, 1)}))
        except Exception:
            break
    while True:
        msg = req_q.get()
        if msg is None:
            return
        jid, P, include_cluster = msg[:3]
        parts = msg[3] if len(msg) > 3 else None
        _run(jid, P, include_cluster, ev_q, out_dir, timing_json, L, step_builder, parts)


def _run(jid, P, include_cluster, ev_q, out_dir, timing_json, L, step_builder, parts=None):
    T = _load_timing(timing_json)
    parts = step_builder.norm_parts(parts)
    full = len(parts) == len(step_builder.ALL_PARTS)
    keys = step_builder.step_keys(parts, include_cluster)
    stages = [{"key": "layout", "label": "배치·동작 경로 계산"}]
    for k in keys:
        cached = k in step_builder._DOCS
        stages.append({"key": "read_" + k, "label": f"{READ_LABEL[k]} STEP 불러오기" + (" (이미 읽음)" if cached else ""),
                       "skip": cached})
    sel = "" if full else " · ".join(step_builder.PART_GROUPS[k][0] for k in parts)
    stages += [{"key": "housing", "label": "EFEM 하우징 조립 (깊이·배치 반영)", "skip": "housing" not in keys},
               {"key": "place", "label": "로봇·LPM·FOUP·얼라이너·FFU 배치"},
               {"key": "save_issg" if include_cluster else ("save" if full else "save_part"), "label": "STEP 파일 쓰기"}]
    for st in stages:
        st["exp"] = 0.0 if st.get("skip") else float(T.get(st["key"], 10))
    cur = {"i": -1}

    def push():
        ev_q.put(("stages", jid, {"stages": stages, "stage": cur["i"]}))

    def go(key):
        now = time.time()
        if cur["i"] >= 0 and not stages[cur["i"]].get("end"):
            stages[cur["i"]]["end"] = now
        for i, st in enumerate(stages):
            if st["key"] == key:
                for j in range(cur["i"] + 1, i):          # stages passed without work (already read)
                    stages[j].setdefault("start", now); stages[j].setdefault("end", now)
                st["start"] = now; cur["i"] = i
                break
        push()

    def log(m):
        ev_q.put(("log", jid, f"{time.strftime('%H:%M:%S')}  {m}"))
        if m.startswith("팀 EFEM 하우징 배치"):
            go("housing")
        elif m.startswith("팀 STEP 배치"):
            go("place")
        elif m.startswith("STEP 저장"):
            go(stages[-1]["key"])
    try:
        t0 = time.time()
        go("layout")
        lay = L.build_layout(P)
        p = lay["params"]
        tag = {"left": "L", "right": "R", "split": "S"}[p["lpm_layout"]]
        name = (f'EFEM_{tag}_R{p["reach"]:.0f}_Z{p["z_stroke"]:.0f}_{"TW" if p["twin_chuck"] else "SG"}_P{p["pedestal_h"]:.0f}'
                f'{"" if full else "_" + ("FRAME" if parts == ["frame"] else "PARTS")}'
                f'{"_ISSG" if include_cluster else ""}_{time.strftime("%m%d_%H%M%S")}.step')
        path = os.path.join(out_dir, name)
        log(f"입력 {json.dumps(p, ensure_ascii=False)}")
        if sel:
            log("저장 부품: " + sel)
        for k in keys:                                   # read the team STEPs one by one (shown as stages)
            if k not in step_builder._DOCS:
                go("read_" + k)
                step_builder.load(k, log)
        step_builder.build_step(lay, path, include_cluster, log, parts)
        stages[-1]["end"] = time.time(); push()
        with open(path[:-5] + "_layout.json", "w", encoding="utf-8") as f:
            json.dump({"project": L.PROJECT, **{k: v for k, v in lay.items() if k != "plan"}}, f, ensure_ascii=False, indent=1)
        _save_timing(timing_json, stages)
        summ = {"frame": {k: lay["frame"][k] for k in ("W", "D", "H")}, "checks": {k: lay["checks"][k] for k in ("n_fail", "interference")},
                "elapsed_s": lay["elapsed_s"], "params": p}
        ev_q.put(("done", jid, {"ok": True, "file": name, "elapsed": round(time.time() - t0, 1),
                                "size_mb": round(os.path.getsize(path) / 1e6, 1), "lay": summ}))
    except Exception as e:  # noqa
        log("오류: " + repr(e))
        log(traceback.format_exc())
        ev_q.put(("done", jid, {"ok": False}))
