"""TriFab EFEM Configurator - desktop launcher.

Opens the program in its own window (TriFab icon, no address bar) instead of a browser tab.
Built into TriFab_EFEM_Configurator.exe by build_exe.bat. The engine (layout, frame analysis, STEP with
cadquery/OpenCascade) keeps running from the program's .venv as a hidden background process; this launcher
only starts it, shows the window, and stops it again when the window is closed.

Window: pywebview (Microsoft Edge WebView2, built into Windows 10/11). If that is missing it falls back to an
Edge app window (--app, also no address bar), then to the normal browser.
"""
import os
import subprocess
import sys
import tempfile
import time
import urllib.request
import json

FROZEN = getattr(sys, "frozen", False)
ROOT = os.path.dirname(os.path.abspath(sys.executable if FROZEN else __file__))


def own_version():
    """VERSION of the engine in THIS folder (engine/layout.py), shown in the window title"""
    import re
    try:
        with open(os.path.join(ROOT, "engine", "layout.py"), encoding="utf-8") as f:
            m = re.search(r'^VERSION\s*=\s*"([^"]+)"', f.read(), re.M)
        return m.group(1) if m else ""
    except OSError:
        return ""


VERSION = own_version()
TITLE = "TriFab EFEM Configurator" + (f" v{VERSION}" if VERSION else "")
WIN = os.name == "nt"
NO_WINDOW = 0x08000000 if WIN else 0          # CREATE_NO_WINDOW: no black console window for the engine

SPLASH = """<!DOCTYPE html><html><head><meta charset="utf-8"><style>
html,body{margin:0;height:100%;font-family:'Malgun Gothic','Pretendard',sans-serif;background:#f4f7fb;color:#0a1f44}
.c{height:100%;display:flex;flex-direction:column;align-items:center;justify-content:center;gap:18px}
img{width:300px}.s{width:44px;height:44px;border:4px solid #dbe4f0;border-top-color:#1d4ed8;border-radius:50%;animation:r 1s linear infinite}
@keyframes r{to{transform:rotate(360deg)}}.t{font-size:15px;color:#475569}.m{font-size:12px;color:#94a3b8}
</style></head><body><div class="c"><img src="data:image/png;base64,__LOGO__"><div class="s"></div>
<div class="t">EFEM Configurator 엔진을 켜는 중…</div><div class="m">첨단AX 반도체장비 카티아설계·해석 AI 캠프 1회차 · 1차 프로젝트 · 3조 TriFab</div></div></body></html>"""


def message(text, title=TITLE):
    if WIN:
        try:
            import ctypes
            ctypes.windll.user32.MessageBoxW(0, text, title, 0x40)
            return
        except Exception:
            pass
    print(text)


def find_python():
    """python of the program's .venv (has cadquery); when run as a script, the current python also works"""
    for p in ((".venv", "Scripts", "python.exe"), (".venv", "bin", "python")):
        f = os.path.join(ROOT, *p)
        if os.path.exists(f):
            return f
    return None if FROZEN else sys.executable


def logo_b64():
    import base64
    f = os.path.join(ROOT, "web", "assets", "trifab_logo_t.png")
    try:
        with open(f, "rb") as fh:
            return base64.b64encode(fh.read()).decode()
    except OSError:
        return ""


def _run(cmd):
    try:
        return subprocess.run(cmd, capture_output=True, text=True, creationflags=NO_WINDOW, timeout=20).stdout or ""
    except Exception:
        return ""


def close_other_engines(ports=range(8765, 8786)):
    """Windows: an EFEM engine from another folder / older version may still be running (old window, old
    desktop shortcut). End it and its window so only this version is on screen. Same version + same folder is kept."""
    if not WIN:
        return []
    closed = []
    for line in _run(["netstat", "-ano", "-p", "TCP"]).splitlines():
        p = line.split()
        if len(p) < 5 or p[3].upper() != "LISTENING" or not p[1].startswith("127.0.0.1:"):
            continue
        try:
            port, pid = int(p[1].rsplit(":", 1)[1]), int(p[4])
        except ValueError:
            continue
        if port not in ports or pid == os.getpid():
            continue
        try:
            with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/params", timeout=1.5) as r:
                info = json.loads(r.read().decode())
        except Exception:
            continue                                     # not our engine
        if "params" not in info or "version" not in info:
            continue
        same_root = os.path.normcase(os.path.normpath(info.get("root", ""))) == os.path.normcase(os.path.normpath(ROOT))
        if info["version"] == VERSION and same_root:
            continue
        # the old launcher (window) is the engine's parent: end that whole tree, else just the engine
        out = _run(["powershell", "-NoProfile", "-Command",
                    f"$p=Get-CimInstance Win32_Process -Filter 'ProcessId={pid}'; if($p){{$q=Get-CimInstance Win32_Process -Filter ('ProcessId='+$p.ParentProcessId); if($q){{$q.ProcessId.ToString()+' '+$q.Name}}}}"]).split()
        target = pid
        if len(out) >= 2 and out[1].lower().startswith("trifab_efem_configurator") and out[0].isdigit():
            target = int(out[0])
        _run(["taskkill", "/PID", str(target), "/T", "/F"])
        closed.append((port, info.get("version"), info.get("root", "?")))
    return closed


def refresh_shortcut():
    """Windows exe: keep the desktop shortcut pointing at this folder (a newer version unzipped elsewhere)"""
    if not (WIN and FROZEN):
        return
    ps = os.path.join(ROOT, "tools", "make_shortcut.ps1")
    if os.path.exists(ps):
        try:
            subprocess.Popen(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", ps],
                             env=dict(os.environ, TF_DIR=ROOT), creationflags=NO_WINDOW,
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        except Exception:
            pass


class Engine:
    def __init__(self):
        self.proc, self.url, self.log = None, None, None

    def start(self, py):
        out = os.path.join(ROOT, "output"); os.makedirs(out, exist_ok=True)
        self.port_file = os.path.join(tempfile.gettempdir(), f"trifab_efem_port_{os.getpid()}.txt")
        if os.path.exists(self.port_file):
            os.remove(self.port_file)
        env = dict(os.environ, EFEM_PORT_FILE=self.port_file, EFEM_PARENT_PID=str(os.getpid()), PYTHONIOENCODING="utf-8")
        self.log = open(os.path.join(out, "engine_log.txt"), "w", encoding="utf-8")
        self.proc = subprocess.Popen([py, os.path.join(ROOT, "app.py"), "--no-browser"], cwd=ROOT, env=env,
                                     stdout=self.log, stderr=subprocess.STDOUT, creationflags=NO_WINDOW,
                                     start_new_session=not WIN)

    def wait_ready(self, timeout=120):
        """URL of the page once the engine answers, or None (engine stopped / too slow)"""
        t0 = time.time()
        while time.time() - t0 < timeout:
            if self.proc.poll() is not None:
                return None
            if os.path.exists(self.port_file):
                try:
                    port = int(open(self.port_file).read().strip())
                    with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/params", timeout=2) as r:
                        info = json.loads(r.read().decode())
                    v = info["version"]
                    if os.path.normcase(os.path.normpath(info.get("root", ""))) != os.path.normcase(os.path.normpath(ROOT)):
                        raise RuntimeError("another folder's engine answered")      # keep waiting for ours
                    self.url = f"http://127.0.0.1:{port}/?v={v}"
                    return self.url
                except Exception:
                    pass
            time.sleep(0.3)
        return None

    def log_tail(self, n=15):
        try:
            self.log.flush()
            with open(self.log.name, encoding="utf-8", errors="replace") as f:
                return "".join(f.readlines()[-n:])
        except Exception:
            return ""

    def stop(self):
        if self.proc and self.proc.poll() is None:
            if WIN:      # the engine also has a STEP worker child process: end the whole tree
                subprocess.run(["taskkill", "/PID", str(self.proc.pid), "/T", "/F"], creationflags=NO_WINDOW,
                               stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            else:
                import signal
                os.killpg(self.proc.pid, signal.SIGTERM)
        try:
            os.remove(self.port_file)
        except OSError:
            pass


def edge_app(url):
    """Edge in app mode: own window without address bar. Returns the process (waits until closed) or None."""
    if not WIN:
        return None
    for base in (os.environ.get("ProgramFiles(x86)", ""), os.environ.get("ProgramFiles", ""), os.environ.get("LOCALAPPDATA", "")):
        exe = os.path.join(base, "Microsoft", "Edge", "Application", "msedge.exe")
        if base and os.path.exists(exe):
            prof = os.path.join(ROOT, "output", "edge_profile")      # own profile = own process, so we can wait on it
            return subprocess.Popen([exe, f"--app={url}", f"--user-data-dir={prof}", "--start-maximized",
                                     "--no-first-run", "--disable-features=Translate"])
    return None


def main():
    py = find_python()
    if not py:
        message("처음 한 번은 같은 폴더의 build_exe.bat 을 실행해 설치해 주세요.\n(Python 가상환경 .venv 가 없습니다)")
        return
    closed = close_other_engines()
    if closed:
        print("closed other EFEM engines:", closed)
    refresh_shortcut()
    eng = Engine()
    eng.start(py)
    try:
        try:
            import webview
        except Exception:
            webview = None
        if webview is not None and "--browser" not in sys.argv:
            try:
                webview.settings["ALLOW_DOWNLOADS"] = True          # STEP / Excel download links
            except Exception:
                pass
            win = webview.create_window(TITLE, html=SPLASH.replace("__LOGO__", logo_b64()), width=1600, height=960,
                                        min_size=(1200, 760), background_color="#f4f7fb")

            def boot(w):
                url = eng.wait_ready()
                if url:
                    w.load_url(url)
                    try:
                        w.maximize()
                    except Exception:
                        pass
                else:
                    tail = eng.log_tail().replace("<", "&lt;")
                    w.load_html(f"<body style='font-family:Malgun Gothic;padding:30px'><h3>엔진을 켜지 못했습니다</h3>"
                                f"<p>output/engine_log.txt 를 확인하거나 run_configurator.bat 으로 실행해 보세요.</p><pre>{tail}</pre></body>")
            try:
                kw = {"gui": "edgechromium"} if WIN else {}       # never the old IE engine (cannot run this page)
                webview.start(boot, win, private_mode=False,
                              storage_path=os.path.join(ROOT, "output", "webview_data"), **kw)
                return
            except Exception as e:                                   # no WebView2 runtime etc.
                print("pywebview failed:", e)
        url = eng.wait_ready()
        if not url:
            message("엔진을 켜지 못했습니다.\n\n" + eng.log_tail())
            return
        p = None if "--browser" in sys.argv else edge_app(url)
        if p is not None:
            p.wait()
        else:
            import webbrowser
            webbrowser.open(url)
            message("브라우저에서 열었습니다. 다 쓰면 이 창의 확인을 눌러 프로그램을 끝내세요.")
    finally:
        eng.stop()


if __name__ == "__main__":
    main()
