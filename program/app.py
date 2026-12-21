"""EFEM Configurator (TriFab) - local program.

    python app.py            -> opens http://127.0.0.1:8765 in the browser

Python engine (layout, motion plan, checks, STEP assembly) + local HTML screen.
"""
import json, os, sys, threading, time, uuid, csv, webbrowser, traceback, datetime
from http.server import ThreadingHTTPServer, SimpleHTTPRequestHandler
from urllib.parse import urlparse

ROOT = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, ROOT)
from engine import layout as L  # noqa: E402

WEB = os.path.join(ROOT, "web")
OUT = os.path.join(ROOT, "output")
LOG_CSV = os.path.join(OUT, "run_log.csv")
NFX_CSV = os.path.join(OUT, "nfx_compare.csv")
os.makedirs(OUT, exist_ok=True)
JOBS = {}
SIZEJOB = {"running": False, "log": [], "result": None, "error": None}


def size_start(body):
    """AI 추천 EFEM 규격 (가로 x 깊이 x 높이) - background thread, screen polls /api/ai/size/status."""
    if SIZEJOB["running"]:
        return dict(SIZEJOB)
    SIZEJOB.update(running=True, log=[], result=None, error=None, t0=time.time(), mode=body.get("mode", "ai"))

    def run():
        from engine import efem_size
        try:
            say = lambda s: SIZEJOB["log"].append(s)
            crit = body.get("crit") or None
            if SIZEJOB["mode"] == "current":
                say("지금 화면 설계로 EFEM 규격 계산 중…")
                res = efem_size.current(L.norm_params(body.get("params", {})), body.get("fem"), crit)
            else:
                fem = dict(body.get("fem") or {}); fem.pop("profile", None)
                res = efem_size.recommend(fem, crit, progress=say)
            if res.get("ok"):
                fn = f"EFEM_size_{time.strftime('%m%d_%H%M%S')}.csv"
                efem_size.to_csv(res, os.path.join(OUT, fn)); res["csv"] = fn
                say(f"완료 ({res.get('t_s')} s) · 결과 저장: output/{fn}")
                res["date"] = time.strftime("%Y-%m-%d %H:%M")
                try:
                    with open(os.path.join(OUT, "EFEM_size_last.json"), "w", encoding="utf-8") as f:
                        json.dump(res, f, ensure_ascii=False, default=lambda o: o.item() if hasattr(o, "item") else str(o))
                except Exception:
                    traceback.print_exc()
            SIZEJOB["result"] = res
        except Exception as e:
            traceback.print_exc(); SIZEJOB["error"] = str(e)
        finally:
            SIZEJOB["running"] = False
    threading.Thread(target=run, daemon=True).start()
    return dict(SIZEJOB)
PORT = int(os.environ.get("EFEM_PORT", "8765"))


def recommend_any(lay, fem=None):
    """'추천': AI design search when a trained model is in models/, else (or if the AI finds nothing the engine
    confirms) the original reach search."""
    if lay["checks"]["n_fail"] == 0:
        return None
    ai = None
    try:
        from engine import ai_model
        ai = ai_model.search(dict(lay["params"], **(fem or {})))
    except Exception as e:
        print("AI 추천 오류:", e)
    if ai and ai.get("found"):
        return ai
    rec = L.recommend(lay["params"], lay)
    if ai and rec:
        rec["text"] = f"(AI 탐색 {ai['n']:,}개 중 엔진 확인 통과안 없음 → 기존 방식) " + rec["text"]
    return rec


def write_log(kind, P, lay=None, extra=None):
    row = {
        "datetime": datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "version": L.VERSION, "action": kind,
        "reach_mm": P.get("reach"), "z_stroke_mm": P.get("z_stroke"), "twin_chuck": P.get("twin_chuck"),
        "pedestal_mm": P.get("pedestal_h"), "lpm_layout": P.get("lpm_layout"),
        "lp_height_mm": P.get("lp_height"), "lpm_pitch_mm": P.get("lpm_pitch") if P.get("lpm_pitch") is not None else "auto",
        "aligner_pos": P.get("aligner_pos"), "robot_x_mm": P.get("robot_x") if P.get("robot_x") is not None else "auto",
        "efem_depth_mm": P.get("efem_depth") if P.get("efem_depth") is not None else "auto", "clear_mm": P.get("clear"),
        "efem_WxDxH": f'{lay["frame"]["W"]:.0f}x{lay["frame"]["D"]:.0f}x{lay["frame"]["H"]:.0f}' if lay else "",
        "checks_fail": lay["checks"]["n_fail"] if lay else "",
        "interference": lay["checks"]["interference"] if lay else "",
        "elapsed_s": (extra or {}).get("elapsed_s", lay["elapsed_s"] if lay else ""),
        "output": (extra or {}).get("output", ""),
    }
    new = not os.path.exists(LOG_CSV)
    if not new:                                   # older log with fewer columns: keep it aside, start a new one
        with open(LOG_CSV, encoding="utf-8-sig") as f:
            head = f.readline().strip().split(",")
        if head != list(row):
            os.replace(LOG_CSV, LOG_CSV[:-4] + "_" + datetime.datetime.now().strftime("%Y%m%d_%H%M%S") + "_old.csv")
            new = True
    with open(LOG_CSV, "a", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=list(row))
        if new:
            w.writeheader()
        w.writerow(row)
    return row


NFX_SEED = os.path.join(ROOT, "assets", "nfx")       # built-in NFX results (50 cases run by the team, 12/17)


def seed_nfx():
    """output/nfx_compare.csv (+ nfx_dataset.csv) missing -> restore the built-in team NFX results, so the
    NFX 대조 card shows the error table and R2/MAE graph right away (the Excel import is only for updates)"""
    import shutil
    for dst, src in ((NFX_CSV, "nfx_compare_seed.csv"), (os.path.join(OUT, "nfx_dataset.csv"), "nfx_dataset_seed.csv")):
        sp = os.path.join(NFX_SEED, src)
        if not os.path.exists(dst) and os.path.exists(sp):
            shutil.copy(sp, dst)


def read_nfx():
    seed_nfx()
    if not os.path.exists(NFX_CSV):
        return []
    with open(NFX_CSV, encoding="utf-8-sig") as f:
        return list(csv.DictReader(f))


def read_log(n=50):
    if not os.path.exists(LOG_CSV):
        return []
    with open(LOG_CSV, encoding="utf-8-sig") as f:
        rows = list(csv.DictReader(f))
    return rows[-n:][::-1]


SWEEP = {"running": False, "done": 0, "n": 0, "ok": 0, "t0": 0, "file": "", "stop": False, "summary": None, "error": ""}
SWEEP_LOG = os.path.join(OUT, "sweep_log.json")
NFXB = {"running": False, "done": 0, "n": 0, "zip": "", "folder": "", "error": "", "t0": 0}
NFX_TRAIN = os.path.join(OUT, "nfx_dataset.csv")


def nfx_batch_start(n, groups):
    """NFX batch pack in a thread: case folders (Nastran .bdf + CSV), result workbook, guide -> output/NFX_BATCH_*.zip"""
    if NFXB["running"]:
        return dict(NFXB)
    NFXB.update(running=True, done=0, n=n, zip="", folder="", error="", t0=time.time())

    def job():
        try:
            import shutil, zipfile
            from engine import nfx_batch
            r = nfx_batch.make(OUT, n, groups, progress=lambda d, t: NFXB.update(done=d, n=t))
            guide = os.path.join(ROOT, "assets", "docs", "NFX_batch_guide.docx")
            if os.path.exists(guide):
                shutil.copy(guide, r["folder"])
            zp = r["folder"] + ".zip"
            with zipfile.ZipFile(zp, "w", zipfile.ZIP_DEFLATED) as z:
                for dp, _, fs in os.walk(r["folder"]):
                    for f in fs:
                        fp = os.path.join(dp, f)
                        z.write(fp, os.path.relpath(fp, OUT))
            NFXB.update(zip=os.path.basename(zp), folder=os.path.basename(r["folder"]))
            write_log("NFX배치", L.norm_params({}), None, {"elapsed_s": round(time.time() - NFXB["t0"], 1),
                                                          "output": os.path.basename(zp)})
        except Exception as e:
            NFXB["error"] = str(e)
        NFXB["running"] = False
    threading.Thread(target=job, daemon=True).start()
    return dict(NFXB)


def read_sweeps():
    try:
        with open(SWEEP_LOG, encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return []


def sweep_status():
    s = {k: v for k, v in SWEEP.items() if k != "stop"}
    el = time.time() - SWEEP["t0"] if SWEEP["t0"] else 0
    s["elapsed_s"] = round(el, 1)
    s["eta_s"] = round(el / SWEEP["done"] * (SWEEP["n"] - SWEEP["done"]), 0) if SWEEP["running"] and SWEEP["done"] else None
    s["dataset_exists"] = os.path.exists(os.path.join(OUT, "dataset.csv"))
    return s


def sweep_start(n, seed):
    """variable sweep -> output/dataset_<stamp>.csv (+ copy output/dataset.csv) in a background thread"""
    if SWEEP["running"]:
        return sweep_status()
    n = max(10, min(n, 20000))
    from engine import dataset
    stamp = time.strftime("%m%d_%H%M%S")
    path = os.path.join(OUT, f"dataset_{stamp}.csv")
    SWEEP.update(running=True, done=0, n=n, ok=0, t0=time.time(), file=os.path.basename(path), stop=False, summary=None, error="")

    def prog(d, total, r):
        SWEEP["done"] = d; SWEEP["ok"] += r.get("out_ok", 0)

    def go():
        try:
            summ = dataset.run(n, path, seed=seed, progress=prog, stop=lambda: SWEEP["stop"])
            import shutil
            shutil.copyfile(path, os.path.join(OUT, "dataset.csv"))
            summ.update(file=os.path.basename(path), seed=seed, datetime=time.strftime("%Y-%m-%d %H:%M:%S"), version=L.VERSION)
            log = read_sweeps(); log.append(summ)
            with open(SWEEP_LOG, "w", encoding="utf-8") as f:
                json.dump(log, f, ensure_ascii=False, indent=1)
            SWEEP["summary"] = summ
        except Exception as e:
            traceback.print_exc(); SWEEP["error"] = str(e)
        finally:
            SWEEP["running"] = False
    threading.Thread(target=go, daemon=True).start()
    return sweep_status()


class StepWorker:
    """runs engine/step_worker.py in its own process (OpenCascade there never blocks this web server)"""
    def __init__(self):
        self.proc = None; self.req = self.ev = None; self.lock = threading.Lock(); self.preloaded = []

    def start(self):
        with self.lock:
            if self.proc is not None and self.proc.is_alive():
                return
            import multiprocessing as mp
            from engine.step_worker import worker_main
            ctx = mp.get_context("spawn")
            self.req, self.ev = ctx.Queue(), ctx.Queue()
            self.proc = ctx.Process(target=worker_main, args=(self.req, self.ev, OUT), daemon=True)
            self.proc.start()
            threading.Thread(target=self._drain, args=(self.ev,), daemon=True).start()

    def _drain(self, ev):
        while True:
            try:
                kind, jid, data = ev.get()
            except Exception:
                return
            if kind == "preload":
                self.preloaded.append(data["key"]); continue
            j = JOBS.get(jid)
            if j is None:
                continue
            if kind == "log":
                j["log"].append(data)
            elif kind == "stages":
                j["stages"], j["stage"] = data["stages"], data["stage"]
            elif kind == "done":
                lay = data.pop("lay", None)
                if data.get("ok") and lay:
                    write_log("STEP", lay["params"], lay, {"elapsed_s": data["elapsed"], "output": data["file"]})
                j.update(done=True, **data)

    def submit(self, jid, P, cluster, parts=None):
        self.start()
        self.req.put((jid, P, cluster, parts))


WORKER = StepWorker()


class H(SimpleHTTPRequestHandler):
    extensions_map = {**SimpleHTTPRequestHandler.extensions_map, ".js": "text/javascript", ".mjs": "text/javascript", ".json": "application/json", ".glb": "model/gltf-binary", ".css": "text/css", ".png": "image/png", ".html": "text/html; charset=utf-8"}
    def __init__(self, *a, **k):
        super().__init__(*a, directory=WEB, **k)

    def end_headers(self):
        # page, script and style are always re-read, so an old app.js from an earlier version is never used
        p = urlparse(self.path).path
        if p == "/" or p.endswith((".html", ".js", ".css")) or p.startswith("/api/"):
            self.send_header("Cache-Control", "no-store, max-age=0")
        super().end_headers()

    def send_head(self):
        p = urlparse(self.path).path
        if p in ("/", "/index.html"):          # version stamp on app.js / style.css (cache busting)
            with open(os.path.join(WEB, "index.html"), encoding="utf-8") as f:
                b = f.read().replace('src="app.js"', f'src="app.js?v={L.VERSION}"').replace('href="style.css"', f'href="style.css?v={L.VERSION}"').encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(b)))
            self.end_headers()
            import io
            return io.BytesIO(b)
        return super().send_head()

    def log_message(self, *a):
        pass

    def _json(self, obj, code=200):
        b = json.dumps(obj, ensure_ascii=False, default=lambda o: o.item() if hasattr(o, "item") else str(o)).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(b)))
        self.end_headers()
        self.wfile.write(b)

    def _body(self):
        n = int(self.headers.get("Content-Length", 0) or 0)
        return json.loads(self.rfile.read(n) or b"{}")

    def do_GET(self):
        u = urlparse(self.path)
        if u.path == "/api/params":
            return self._json({"params": L.PARAMS, "fixed": L.FIXED, "version": L.VERSION, "root": ROOT})
        if u.path == "/api/team_frame/meta":
            from engine import frame_fem
            return self._json(frame_fem.team_meta())
        if u.path == "/api/logs":
            return self._json(read_log())
        if u.path == "/api/nfx_compare":
            from engine import frame_fem
            rows = read_nfx()
            return self._json({"rows": rows[::-1], "stats": frame_fem.compare_stats(rows), "reference": frame_fem.NFX_REFERENCE})
        if u.path == "/api/ai/info":
            from engine import ai_model
            return self._json(ai_model.info())
        if u.path == "/api/nfx_batch/status":
            return self._json(dict(NFXB, elapsed_s=round(time.time() - NFXB["t0"], 1) if NFXB["t0"] else 0))
        if u.path == "/api/ai/size/status":
            if not SIZEJOB["running"] and SIZEJOB["result"] is None:      # 지난번 결과를 다시 보여 줌
                try:
                    with open(os.path.join(OUT, "EFEM_size_last.json"), encoding="utf-8") as f:
                        SIZEJOB["result"] = json.load(f); SIZEJOB["log"] = ["지난번 계산 결과 (" + SIZEJOB["result"].get("date", "") + ")"]
                except Exception:
                    pass
            return self._json(dict(SIZEJOB, t_s=round(time.time() - SIZEJOB.get("t0", time.time()), 1)))
        if u.path == "/api/sweep/status":
            return self._json(sweep_status())
        if u.path == "/api/timesave":
            from engine import timesave
            return self._json(timesave.table(OUT, LOG_CSV, read_sweeps()))
        if u.path.startswith("/api/job/"):
            j = JOBS.get(u.path.split("/")[-1])
            if j and not j["done"] and (WORKER.proc is None or not WORKER.proc.is_alive()):
                j["log"].append("오류: STEP 작업 프로세스가 멈췄습니다 (메모리 부족 등). 프로그램을 다시 켜 주세요.")
                j.update(done=True, ok=False)
            return self._json(j or {"error": "no job"}, 200 if j else 404)
        if u.path.startswith("/output/"):
            fn = os.path.basename(u.path)
            fp = os.path.join(OUT, fn)
            if not os.path.exists(fp):
                return self._json({"error": "not found"}, 404)
            self.send_response(200)
            self.send_header("Content-Type", "application/octet-stream")
            self.send_header("Content-Disposition", f'attachment; filename="{fn}"')
            self.send_header("Content-Length", str(os.path.getsize(fp)))
            self.end_headers()
            with open(fp, "rb") as f:
                while True:
                    b = f.read(1 << 20)
                    if not b:
                        break
                    self.wfile.write(b)
            return
        if u.path == "/api/open_output":
            if os.name == "nt":
                os.startfile(OUT)  # noqa
            return self._json({"ok": True, "path": OUT})
        return super().do_GET()

    def do_POST(self):
        if urlparse(self.path).path == "/api/ai/size/start":
            return self._json(size_start(self._body()))
        from engine import efem_size
        with efem_size.LOCK:                     # AI 규격 계산이 프레임 크기를 잠깐 바꾸는 동안에는 기다림
            return self._do_POST()

    def _do_POST(self):
        u = urlparse(self.path)
        try:
            body = self._body()
        except Exception:
            body = {}
        if u.path == "/api/recommend":          # slower search, asked for separately by the screen
            lay = L.build_layout(body.get("params", {}))
            return self._json({"recommend": recommend_any(lay, body.get("fem")), "params": lay["params"]})
        if u.path == "/api/layout":
            lay = L.build_layout(body.get("params", {}))
            rec = recommend_any(lay) if body.get("recommend", False) else None
            if body.get("log", True):
                write_log("계산", lay["params"], lay)
            lay["recommend"] = rec
            return self._json(lay)
        if u.path == "/api/frame":                 # structural analysis / auto reinforcement (teammate engine)
            from engine import frame_fem
            lay = L.build_layout(body.get("params", {}))
            out, _, hist = frame_fem.run(lay, body.get("opts", {}))
            h = out["history"]
            write_log("구조해석" if len(h) == 1 else "자동보강", lay["params"], lay, {"elapsed_s": out["elapsed_s"]})
            return self._json(out)
        if u.path == "/api/team_frame":            # teammate's layout sizing (comparison)
            from engine import frame_fem
            out = frame_fem.team_layout(body.get("inputs", {}), body.get("parts", "saved"), body.get("action", "size"))
            if "sz" in out:
                z = out["sz"]
                write_log("팀원배치", {"lpm_layout": z["layout"]}, {"frame": {"W": z["W"], "D": z["D"], "H": z["H"]},
                          "checks": {"n_fail": len(z["issues"]), "interference": int(z["interference"])}, "elapsed_s": out["elapsed_s"]})
            return self._json(out)
        if u.path == "/api/frame/export":
            from engine import frame_fem
            import zipfile
            lay = L.build_layout(body.get("params", {}))
            stamp = time.strftime("%m%d_%H%M%S")
            files = frame_fem.export(body.get("kind", "bom"), lay, body.get("opts", {}), OUT, stamp)
            if len(files) > 1:                      # NFX csv set -> one zip for download
                zp = os.path.join(OUT, f"NFX_frame_{stamp}.zip")
                with zipfile.ZipFile(zp, "w", zipfile.ZIP_DEFLATED) as z:
                    for f in files:
                        z.write(f, os.path.basename(str(f)))
                files = [zp]
            return self._json({"files": [os.path.basename(str(f)) for f in files]})
        if u.path == "/api/ai/predict":           # AI model vs engine for the current variables
            from engine import ai_model, dataset
            P = dict(L.norm_params(body.get("params", {})), **(body.get("fem") or {}))   # + stage ② loads/profile
            t0 = time.time(); pred = ai_model.predict(P); t_ai = time.time() - t0
            if pred is None:
                return self._json({"loaded": False})
            eng = dataset.evaluate(P) if body.get("engine", True) else None
            return self._json({"loaded": True, "pred": pred, "engine": eng, "t_ai_s": t_ai,
                               "t_engine_s": eng["t_total_s"] if eng else None})
        if u.path == "/api/sweep/start":
            return self._json(sweep_start(int(body.get("n", 500)), int(body.get("seed", int(time.time()) % 100000))))
        if u.path == "/api/sweep/stop":
            SWEEP["stop"] = True
            return self._json(sweep_status())
        if u.path == "/api/partlist":
            from engine import partlist
            lay = L.build_layout(body.get("params", {}))
            t0 = time.time(); d = partlist.build(lay)
            if body.get("fmt"):
                stamp = time.strftime("%m%d_%H%M%S")
                path = partlist.export(lay, OUT, stamp, body["fmt"])
                write_log("파트리스트", lay["params"], lay, {"elapsed_s": round(time.time() - t0, 2), "output": os.path.basename(path)})
                return self._json({"files": [os.path.basename(path)]})
            return self._json(d)
        if u.path == "/api/nfx_batch/start":
            return self._json(nfx_batch_start(max(1, min(200, int(body.get("n", 50)))), max(1, min(10, int(body.get("groups", 5))))))
        if u.path == "/api/nfx_batch/import":       # filled result workbook (base64) -> nfx_compare.csv + nfx_dataset.csv
            import base64, tempfile
            from engine import nfx_batch, frame_fem
            fd, tmp = tempfile.mkstemp(suffix=".xlsx")
            with os.fdopen(fd, "wb") as f:
                f.write(base64.b64decode(body.get("b64", "")))
            try:
                r = nfx_batch.import_results(tmp, NFX_CSV, NFX_TRAIN)
            except Exception as e:
                return self._json({"error": str(e)})
            finally:
                os.remove(tmp)
            rows = read_nfx()
            write_log("NFX결과가져오기", L.norm_params({}), None, {"output": f"{r['imported']}건"})
            return self._json({"import": r, "rows": rows[::-1], "stats": frame_fem.compare_stats(rows),
                               "reference": frame_fem.NFX_REFERENCE})
        if u.path == "/api/nfx_parse":
            from engine import frame_fem
            return self._json({"values": frame_fem.parse_nfx_csv(body.get("text", ""), body.get("ffu_node"), body.get("robot_node"))})
        if u.path == "/api/nfx_compare":            # NFX result vs this program's beam model, kept for accuracy stats
            from engine import frame_fem
            lay = L.build_layout(body.get("params", {}))
            opts = body.get("opts", {})
            out, sz, hist = frame_fem.run(lay, opts)
            h = out["history"][0 if body.get("stage") == "before" else -1]
            prog = {"dmax": h["dmax"], "d_ffu": h["d_ffu"], "d_robot": h["d_robot"], "smax": h["smax"], "f1": (h["f"] or [None])[0]}
            nfx = {k: body.get("nfx", {}).get(k) for k in prog}
            P = lay["params"]
            row = {"datetime": time.strftime("%Y-%m-%d %H:%M:%S"), "version": L.VERSION, "case": body.get("case", ""),
                   "stage": "보강 전" if body.get("stage") == "before" else "보강 후", "applied": "+".join(h["applied"]),
                   "efem_WxDxH": f'{sz["W"]:.0f}x{sz["D"]:.0f}x{sz["H"]:.0f}', "profile": sz["profile"],
                   "reach_mm": P["reach"], "lpm_layout": P["lpm_layout"], "ffu_kg": out["loads"]["ffu_kg"],
                   "robot_kg": out["loads"]["robot_kg"], "robot_force_N": out["loads"]["robot_force"], "lpm_kg": out["loads"]["lpm_kg"]}
            for k in prog:
                row[f"prog_{k}"] = "" if prog[k] is None else round(prog[k], 5)
                row[f"nfx_{k}"] = "" if nfx[k] in (None, "") else float(nfx[k])
                row[f"err_{k}_pct"] = (round((prog[k] - float(nfx[k])) / float(nfx[k]) * 100, 2)
                                       if nfx[k] not in (None, "") and prog[k] is not None and float(nfx[k]) else "")
            if body.get("save"):
                new = not os.path.exists(NFX_CSV)
                with open(NFX_CSV, "a", newline="", encoding="utf-8-sig") as f:
                    w = csv.DictWriter(f, fieldnames=list(row))
                    if new:
                        w.writeheader()
                    w.writerow(row)
                write_log("NFX대조", P, lay, {"output": os.path.basename(NFX_CSV)})
            rows = read_nfx()
            return self._json({"row": row, "bc": frame_fem.bc_summary(sz, out["loads"]), "rows": rows[::-1],
                               "stats": frame_fem.compare_stats(rows), "reference": frame_fem.NFX_REFERENCE})
        if u.path == "/api/step":
            jid = uuid.uuid4().hex[:8]
            JOBS[jid] = {"id": jid, "log": [], "done": False, "t0": time.time(), "stages": [], "stage": -1}
            WORKER.submit(jid, body.get("params", {}), bool(body.get("cluster")), body.get("parts"))
            return self._json({"job": jid})
        return self._json({"error": "unknown"}, 404)


def _running_version(port):
    """version of an EFEM Configurator already running on this port (None if the port is free / not ours)"""
    import urllib.request
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/params", timeout=1.5) as r:
            return json.loads(r.read().decode("utf-8")).get("version", "?")
    except Exception:
        return None


def _alive(pid):
    if os.name == "nt":
        import ctypes
        k = ctypes.windll.kernel32
        h = k.OpenProcess(0x1000, False, pid)          # PROCESS_QUERY_LIMITED_INFORMATION
        if not h:
            return False
        code = ctypes.c_ulong()
        k.GetExitCodeProcess(h, ctypes.byref(code)); k.CloseHandle(h)
        return code.value == 259                       # STILL_ACTIVE
    try:
        os.kill(pid, 0)
        return True
    except OSError:
        return False


def _watch_parent(pid):
    while _alive(pid):
        time.sleep(2)
    try:
        if WORKER.proc is not None:
            WORKER.proc.terminate()
    finally:
        os._exit(0)


class Server(ThreadingHTTPServer):
    # Windows: SO_REUSEADDR (HTTPServer default) lets a 2nd program bind a port that is already in use, and the
    # OLD program keeps answering -> a new version showed the old screen. Use an exclusive bind instead.
    allow_reuse_address = os.name != "nt"

    def server_bind(self):
        import socket
        if os.name == "nt" and hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
            self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        super().server_bind()


def main():
    port, srv = PORT, None
    for p in range(PORT, PORT + 20):
        v = _running_version(p)          # something of ours already answers here: never share the port
        try:
            if v is not None:
                raise OSError("in use")
            srv = Server(("127.0.0.1", p), H); port = p
            break
        except OSError:
            print(f"[!] 포트 {p}는 이미 사용 중" + (f": 이전에 켠 EFEM Configurator v{v} 창이 아직 열려 있습니다. 그 검은 창은 닫아 주세요." if v else ""))
    if srv is None:
        print("빈 포트를 찾지 못했습니다. 열려 있는 EFEM Configurator 창을 모두 닫고 다시 실행해 주세요."); return
    if os.environ.get("EFEM_PORT_FILE"):           # desktop launcher reads the port it should open
        with open(os.environ["EFEM_PORT_FILE"], "w") as f:
            f.write(str(port))
    url = f"http://127.0.0.1:{port}/"
    print("EFEM Configurator", L.VERSION, "->", url + f"?v={L.VERSION}")
    print("창을 닫으면 프로그램이 끝납니다 (Ctrl+C).")
    if os.environ.get("EFEM_PARENT_PID"):          # started by the desktop launcher: end together with its window
        threading.Thread(target=_watch_parent, args=(int(os.environ["EFEM_PARENT_PID"]),), daemon=True).start()
    WORKER.start()          # STEP worker process: reads the team STEPs in the background, never blocks this screen
    if "--no-browser" not in sys.argv:
        # ?v= makes the browser fetch a fresh page even if it kept an old copy of index.html from an earlier version
        threading.Timer(1.0, lambda: webbrowser.open(url + f"?v={L.VERSION}")).start()
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
