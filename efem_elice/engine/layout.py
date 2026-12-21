"""EFEM Configurator - layout engine (pure Python, no CAD needed).

Input 5 values -> EFEM layout, robot kinematics, motion plan, DMU checks.
All lengths in mm, world = ISSG cluster coordinates (fab floor z=0, VTM centre x=y=0,
EFEM on the -Y side of the cluster). Angles in degrees unless noted.
"""
import math, json, time
from .housing import TEAM, transform as housing_transform

VERSION = "1.4.5"   # 12/18: 내부 깊이 790(바깥 850), 최소 여유 5 mm, 얼라이너 척 로봇 쪽
PROJECT = "첨단AX 반도체장비 카티아설계·해석 AI 캠프 1회차 1차프로젝트 3조 TriFab"

# ---------------------------------------------------------------- inputs
PARAMS = {
    "reach":     {"label": "로봇 리치",       "group": "robot",       "unit": "mm", "default": 1050, "min": 800, "max": 1100, "step": 1,
                  "help": "어깨 축 ~ 웨이퍼 중심 최대 거리. 링크1·링크2·핸드를 같은 비율로 늘림 (R9 원본 917)"},
    "z_stroke":  {"label": "Z 스트로크",      "group": "robot",      "unit": "mm", "default": 350, "min": 250, "max": 600, "step": 10,
                  "help": "리프트 상하 이동량 (R9 모델 기준 350, 팀 확인 필요)"},
    "twin_chuck": {"label": "트윈척",          "group": "robot",          "unit": "",  "default": True, "type": "bool",
                  "help": "핸드 2개(독립 회전) / 1개"},
    "pedestal_h": {"label": "로봇 받침대 높이", "group": "robot", "unit": "mm", "default": 150, "min": 0, "max": 300, "step": 5,
                  "help": "바닥(FFL) ~ 로봇 설치면 높이"},
    "lpm_layout": {"label": "LPM 배치",        "group": "lpm",        "unit": "",  "default": "left", "type": "choice",
                  "choices": {"left": "왼쪽 2대", "right": "오른쪽 2대", "split": "양끝 분리"},
                  "help": "로드포트 2대 고정. 양끝 분리는 가운데를 비움, 빈 자리는 블랭크 커버"},
    "lp_height": {"label": "로드포트 높이",     "unit": "mm", "default": 900, "min": 850, "max": 950, "step": 5,
                  "group": "lpm",
                  "help": "바닥(FFL) ~ FOUP 안착면(키네마틱 핀) 높이, SEMI E15.1 기준 900. FOUP 1~25번 슬롯 높이가 같이 움직여 로봇 Z 범위·정면 창 통과 검증에 연동"},
    # ---- detail inputs (from the teammate program EFEM_Frame_Auto, mapped onto the team model)
    "robot_x":   {"label": "로봇 중심 X",      "unit": "mm", "default": None, "min": -400, "max": 400, "step": 5,
                  "type": "auto", "group": "place",
                  "help": "0 = EFEM 가운데, +는 오른쪽. 자동이면 FOUP·로드락 사이에서 가장 좋은 위치를 찾음"},
    "lpm_pitch": {"label": "LPM 간격",         "unit": "mm", "default": None, "min": 505, "max": 785, "step": 5,
                  "type": "auto", "group": "lpm",
                  "help": "두 로드포트 중심 거리 (SEMI 최소 505). 자동 = 팀 하우징 창 위치 (몰기 580, 양끝 785). 바꾸면 정면 패널 창을 새 위치로 다시 만듦"},
    "aligner_pos": {"label": "얼라이너 위치",   "unit": "", "default": "auto", "type": "choice", "group": "place",
                  "choices": {"auto": "자동", "none": "없음", "left": "왼쪽", "right": "오른쪽"},
                  "help": "자동 = 팀 얼라이너 테이블(빈 LPM 쪽). 왼쪽·오른쪽 = 그쪽 옆벽 근처에서 간섭 없는 자리 탐색. 없음 = FOUP → 로드락 직행"},
    "efem_depth": {"label": "EFEM 깊이 D",     "unit": "mm", "default": None, "min": 700, "max": 1200, "step": 5,
                  "type": "auto", "group": "frame",
                  "help": "자동이면 최종 모델(내부 790 = 바깥 850)에서 시작해 선회 반경이 크면 늘림. 값을 넣으면 그 바깥 깊이로 검증"},
    "clear":     {"label": "최소 여유 간격",    "unit": "mm", "default": 5, "min": 5, "max": 50, "step": 1,
                  "group": "crit",
                  "help": "로봇–벽·FFU·바닥·얼라이너 사이에 남길 간격 (간섭 검증과 깊이 자동 산출에 씀)"},
}
PARAMS = {k: PARAMS[k] for k in ("reach", "z_stroke", "twin_chuck", "pedestal_h", "lpm_layout", "lp_height",
                                 "lpm_pitch", "aligner_pos", "robot_x", "efem_depth", "clear")}
FIXED = {"lpm_count": 2, "ffu": "EP01-FFU-000 1175 x 650", "recipe": "ISSG 1: 3 nm / 2: 6 nm"}

# ---------------------------------------------------------------- fixed geometry (from the STEP files)
# ATM_R9_ASSY_v3.stp (group names = STEP product names)
ROBOT = {
    "L1": 292.5,           # shoulder -> elbow   (452)
    "L2": 301.4,           # elbow -> wrist      (511)
    "H": 323.4,            # wrist -> wafer centre (537 / 559)
    "elbow0": (0.0, 292.5), "wrist0": (-301.4, 292.5),
    "a1_0": 90.0, "a2_0": 180.0, "a3_0": {"537": 210.0, "559": 195.4},
    "w1": 53.0, "w2": 48.5, "wh": 40.0,       # half widths for collision capsules
    "wafer_z_top": {"537": 1099.0, "559": 1113.0},   # wafer z above robot base at top of stroke (as modelled)
    "stroke0": 350.0,      # stroke the R9 model is built for
    "housing_h": 636.0, "housing_z0": -8.0,           # 210 base housing height / bottom
    "top_z": 1117.5,       # highest point of robot in modelled pose
    "link_zband": (-155.0, 20.0),                    # links occupy wafer_z-155 .. wafer_z+20
}
LPM = {"w": 500.0, "pitch": 505.0, "back": 42.0, "front": -520.0, "h": 1366.5, "stage_z": 900.0}
# FOUP on the LPM (FOUP frame: origin = wafer centre, Z 0 = KC datum, door -Y; KC V-grooves at (0, 120), (+-115, -80))
# LPM stage pins (EP01-LPM-000, SEMI E57): (+-115, -183), (0, -383) in LPM coords, tips at z 900.
# FOUP turned 180 deg (door +Y) -> grooves sit on the pins when wafer centre = LPM y -263  => seat_dy 263.
# Docking moves the FOUP 50 mm (SMC CXSM15-50) to the port plate: wafer centre -213 = where the robot picks.
FOUP = {"seat_dy": 263.0, "dock_stroke": 50.0, "wafer_dy": 213.0, "slot1": 44.0, "pitch": 10.0, "slots": 25, "t": 0.775,
        "door_y": 165.5, "w": 415.4, "d": 332.8, "h": 336.9}
ALIGNER = {"wafer_z": 204.0, "wafer_y": 98.05, "foot": (-110, -150, 110, 150), "top": 299.0,
           "body": (-110, -158.2, 110, 150.0)}
FFU = {"w": 1175.0, "d": 650.0, "z_lo": -58.2, "z_hi": 305.2}

# EFEM frame (team model EFEM_부품추가.step: 1380 x 790 x 1900, 30 x 30 profiles)
FRAME = {"W": 1380.0, "D_team": 850.0,   # 최종 모델: 내부 깊이 790 + 프로파일 30 x 2 = 바깥 850
         "H": 1900.0, "prof": 30.0, "feet": 120.6,
         "ffu_bar_z": 1500.0, "front_panel_t": 10.0, "panel_t": 3.0, "rear_gap": 5.0}

# ISSG v24 fix4 cluster (ISSG_Cluster_Full_24_SEMI1100_fix4.stp)
CLUSTER = {
    "efem_face_y": -1210.3,
    "LL1": (300.0, -927.7, 1090.0), "LL2": (-300.0, -927.7, 1090.0),
    "ISSG1": (-540.0, 935.3, 1100.0), "ISSG2": (540.0, 935.3, 1100.0), "ISSG3": (1080.0, 0.0, 1100.0),
    "COOL": (-990.0, 0.0, 1085.0), "VTM": (0.0, 0.0, 1100.0),
}

CLEAR = 5.0      # default (12/18: 벽–ATM 5 mm) minimum clearance target (mm); per-run value comes from the "clear" input
import threading as _th
_TL = _th.local()


def _clr():
    return getattr(_TL, "clear", CLEAR)


def _rot(v, deg):
    c, s = math.cos(math.radians(deg)), math.sin(math.radians(deg))
    return (v[0] * c - v[1] * s, v[0] * s + v[1] * c)


def norm_params(p):
    out = {}
    for k, d in PARAMS.items():
        v = p.get(k, d["default"]) if p else d["default"]
        if d.get("type") == "bool":
            v = bool(v) if not isinstance(v, str) else v.lower() in ("1", "true", "yes", "on")
        elif d.get("type") == "choice":
            v = v if v in d["choices"] else d["default"]
        elif d.get("type") == "auto":
            if v is None or (isinstance(v, str) and v.strip().lower() in ("", "auto", "none", "자동")):
                v = None
            else:
                v = max(d["min"], min(d["max"], float(v)))
        else:
            v = float(v)
            v = max(d["min"], min(d["max"], v))
        out[k] = v
    return out


# ---------------------------------------------------------------- robot kinematics
class Robot:
    def __init__(self, reach, stroke, twin, base_xy, base_z):
        R = ROBOT
        self.k = reach / (R["L1"] + R["L2"] + R["H"])
        self.L1, self.L2, self.H = R["L1"] * self.k, R["L2"] * self.k, R["H"] * self.k
        self.reach = reach
        self.stroke = stroke
        self.dS = stroke - R["stroke0"]
        self.twin = twin
        self.bx, self.by = base_xy
        self.bz = base_z
        self.hand = "537"          # lower hand carries the wafer in the plan
        # wafer height range of the carrying hand (world z)
        self.z_top = base_z + R["wafer_z_top"][self.hand] + self.dS
        self.z_bot = self.z_top - stroke

    def ik(self, cx, cy, a3, elbow=+1):
        """wafer centre (world) + hand heading a3 -> (a1, a2, a3) absolute angles or None"""
        wx = cx - self.bx - self.H * math.cos(math.radians(a3))
        wy = cy - self.by - self.H * math.sin(math.radians(a3))
        d = math.hypot(wx, wy)
        L1, L2 = self.L1, self.L2
        if d > L1 + L2 - 1e-6 or d < abs(L1 - L2) + 1e-6:
            return None
        c = (L1 * L1 + d * d - L2 * L2) / (2 * L1 * d)
        b = math.degrees(math.acos(max(-1, min(1, c))))
        base = math.degrees(math.atan2(wy, wx))
        a1 = base + elbow * b
        ex, ey = L1 * math.cos(math.radians(a1)), L1 * math.sin(math.radians(a1))
        a2 = math.degrees(math.atan2(wy - ey, wx - ex))
        return (a1, a2, a3)

    def fk(self, a1, a2, a3):
        E = (self.bx + self.L1 * math.cos(math.radians(a1)), self.by + self.L1 * math.sin(math.radians(a1)))
        W = (E[0] + self.L2 * math.cos(math.radians(a2)), E[1] + self.L2 * math.sin(math.radians(a2)))
        C = (W[0] + self.H * math.cos(math.radians(a3)), W[1] + self.H * math.sin(math.radians(a3)))
        return E, W, C

    def swing_radius(self):
        """smallest envelope radius for rotating: wafer offset e along the hand (see notes)"""
        R = ROBOT
        e = max(0.0, (self.H + R["w2"] - 150.0) / 2)
        return max(self.L1 + R["w1"], self.H - e + R["w2"], e + 150.0), e


# ---------------------------------------------------------------- layout
def lpm_slots(layout, W_in, pitch=None):
    """LPM window centres from the team housing (left = as drawn, right = mirrored, split = both ends).
    pitch (centre distance) moves LPM2 (left/right) or both ends symmetrically (split)."""
    a, b = TEAM["lpm_x"]
    if pitch is not None:
        if layout == "split":
            h = pitch / 2
            return [-h, h], (-h + 265.0, h - 265.0)
        b = a + pitch
    if layout == "left":
        return [a, b], (b + 250.0, W_in / 2)
    if layout == "right":
        return [-b, -a], (-W_in / 2, -b - 250.0)
    return [a, -a], (a + 265.0, -a - 265.0)


def recommend(params, lay=None):
    """smallest reach (10 mm steps) that gives 0 failed checks with the other inputs unchanged.
    Coarse 30 mm steps first, then 10 mm steps back inside the last gap (fewer layout runs)."""
    P = norm_params(params)
    lay = lay or build_layout(P)
    if lay["checks"]["n_fail"] == 0:
        return None
    r0, top = int(P["reach"]), int(PARAMS["reach"]["max"])
    ok = {}

    def test(r):
        if r not in ok:
            l2 = build_layout(dict(P, reach=r))
            ok[r] = l2 if l2["checks"]["n_fail"] == 0 else None
        return ok[r]

    prev, hit = r0, None
    for r in list(range(r0 + 30, top + 1, 30)) + ([top] if (top - r0) % 30 else []):
        if test(r):
            hit = r
            break
        prev = r
    if hit is None:
        extra = " 세부 설계(로봇 X·EFEM 깊이)를 자동으로 돌려 보는 것도 방법입니다." if (P["robot_x"] is not None or P["efem_depth"] is not None) else ""
        return {"reach": None, "text": "리치만 바꿔서는 통과하는 값이 없습니다. LPM 배치·로드포트 높이·받침대 높이·Z 스트로크를 바꿔 보세요." + extra}
    for r in range(prev + 10, hit, 10):
        if test(r):
            hit = r
            break
    l2 = ok[hit]
    return {"reach": hit, "D": l2["frame"]["D"],
            "text": f"로봇 리치를 {hit} mm 이상으로 하면 검증 항목이 모두 통과합니다 (EFEM 깊이 {l2['frame']['D']:.0f} mm)."}


def build_layout(params):
    t0 = time.time()
    P = norm_params(params)
    _TL.clear = float(P["clear"])
    F = FRAME
    W = F["W"]; W_in = W - 2 * F["prof"]
    z0 = F["feet"]                         # frame bottom above floor

    # robot geometry first (needed for depth)
    tmp = Robot(P["reach"], P["z_stroke"], P["twin_chuck"], (0, 0), P["pedestal_h"])
    r_sw, e_rot = tmp.swing_radius()
    D_in_need = 2 * (r_sw + _clr())          # 12/18: 벽–ATM 여유 = 최소 여유 간격만 (추가 5 mm 없앰)
    if P["efem_depth"] is not None:                      # user depth: verify as given
        D_in = P["efem_depth"] - 2 * F["prof"]
    else:
        D_in = max(F["D_team"] - 2 * F["prof"], math.ceil(D_in_need / 5) * 5)
    D = D_in + 2 * F["prof"]
    yE = CLUSTER["efem_face_y"] - F["rear_gap"] - F["panel_t"] - D / 2   # frame centre y
    y_fi, y_ri = yE - D_in / 2, yE + D_in / 2                          # inner faces
    y_front_out = yE - D / 2 - F["front_panel_t"]

    xs, bay = lpm_slots(P["lpm_layout"], W_in, P["lpm_pitch"])
    lpm_y = y_front_out - LPM["back"]
    lp_dz = P["lp_height"] - LPM["stage_z"]          # LPM model is built for a 900 mm load height
    lpms = [{"id": f"LPM{i+1}", "x": x, "y": lpm_y, "z": lp_dz, "rot": 0.0} for i, x in enumerate(xs)]
    # drawn seated on the kinematic pins (before docking); the robot works on the docked position y_dock
    foups = [{"id": f"FOUP{i+1}", "x": x, "y": lpm_y - FOUP["seat_dy"], "y_dock": lpm_y - FOUP["wafer_dy"],
              "z": P["lp_height"], "rot": 180.0}
             for i, x in enumerate(xs)]

    # robot x: minimax between FOUP and LL targets (searched +-), y = middle of the interior
    tx = [f["x"] for f in foups] + [CLUSTER["LL1"][0], CLUSTER["LL2"][0]]
    bx0 = round((min(tx) + max(tx)) / 2, 1)
    by = round(yE, 1)
    # aligner candidates: empty LPM bay (front/middle/rear) and both side ends
    ax_c = [W_in / 2 - 175, -(W_in / 2 - 175)]
    if bay[1] - bay[0] >= 300:
        ax_c.insert(0, (bay[0] + bay[1]) / 2)
    ay_c = [y_fi + 175, (y_fi + y_ri) / 2, y_ri - 175]
    g_ctx = dict(W=W, W_in=W_in, D=D, D_in=D_in, yE=yE, y_fi=y_fi, y_ri=y_ri, z0=z0,
                                       xs=xs, bay=bay, lpms=lpms, foups=foups)
    best = None
    n_try = 0
    table = None
    if P["lpm_layout"] in ("left", "right"):          # team aligner table (mirrored for 'right')
        sx = 1.0 if P["lpm_layout"] == "left" else -1.0
        table = (sx * TEAM["aligner_table"]["x"], yE + TEAM["aligner_table"]["y"])
        # aligner base anywhere on the team table top (x 370..688, y +-170): centre first, then shifted
        ax_c = [sx * x for x in (TEAM["aligner_table"]["x"], 555.0, 578.0)]
        ay_c = [yE + y for y in (0.0, -40.0, -80.0, 40.0)]
    fixed_x = P["robot_x"] is not None
    side = {"left": -1.0, "right": 1.0}.get(P["aligner_pos"])
    tsx = None if table is None else (1.0 if P["lpm_layout"] == "left" else -1.0)
    if side is not None and side != tsx:          # user side without the team table there: search near that wall
        table = None
        ax_c = [side * (W_in / 2 - 175), side * (W_in / 2 - 230)]
        ay_c = [y_fi + 175, (y_fi + y_ri) / 2, y_ri - 175]
    if P["aligner_pos"] == "none":
        ax_c, ay_c = ax_c[:1], ay_c[:1]
    for dbx in ((0,) if fixed_x else (0, -40, 40, -80, 80, -120, 120)):
        if fixed_x:
            bx = float(P["robot_x"])
        else:
            bx = max(-W_in / 2 + r_sw + _clr(), min(W_in / 2 - r_sw - _clr(), bx0 + dbx))
        for ax in ax_c:
            for ay_w in ay_c:
                if table is None and P["aligner_pos"] != "none":
                    if abs(ax - bx) < r_sw + 150 and abs(ay_w - by) < r_sw + 150:
                        continue          # inside the swing circle
                    if any(abs(ax - x) < 150 + 150 + 10 for x in xs) and ay_w < by:
                        continue          # in front of a FOUP path
                n_try += 1
                lay = _place(P, bx, by, ax, ay_w, table is not None, g_ctx)
                ck = lay["checks"]
                score = (ck["n_fail"], -ck["min_clear"], abs(dbx))
                if best is None or score < best[0]:
                    best = (score, lay)
    lay = best[1]
    lay["frame"]["members"] = frame_members(lay)
    lay["housing"] = housing_transform(lay)
    lay["search"] = {"candidates": n_try, "chosen": {"robot_x": lay["robot"]["base"][0],
                     "aligner": lay["aligner"]["wafer"]}}
    lay["elapsed_s"] = round(time.time() - t0, 3)
    return lay


def _place(P, bx, by, ax, ay_w, on_table, g):
    """one candidate layout (g = shared numbers of this build_layout call; no globals: requests run in threads)"""
    F = FRAME
    W, W_in, D, D_in, yE, y_fi, y_ri, z0, xs, bay, lpms, foups = (g[k] for k in (
        "W", "W_in", "D", "D_in", "yE", "y_fi", "y_ri", "z0", "xs", "bay", "lpms", "foups"))
    robot = Robot(P["reach"], P["z_stroke"], P["twin_chuck"], (bx, by), P["pedestal_h"])
    r_sw, e_rot = robot.swing_radius()
    # aligner sits on the team table: wafer height = table top + aligner wafer height
    az_w = z0 + TEAM["aligner_table"]["top"] + ALIGNER["wafer_z"]
    az_w = min(max(az_w, robot.z_bot + 20), robot.z_top - 20)
    wy = ALIGNER["wafer_y"]
    if on_table:              # (ax, ay_w) is the aligner base = table centre; wafer is offset along the hand
        a_head = math.degrees(math.atan2(ay_w - by, ax - bx))
        ox, oy = _rot((0.0, -wy), a_head + 90.0)          # 척(웨이퍼)이 본체보다 로봇 쪽
        base = (ax, ay_w); ax, ay_w = ax - ox, ay_w - oy
    a_head = math.degrees(math.atan2(ay_w - by, ax - bx))     # radial approach
    a_rot = a_head + 90.0     # 12/18: 얼라이너 척(웨이퍼 쪽, 로컬 +Y)이 로봇을 향함 → 본체는 로봇 반대쪽
    ox, oy = _rot((0.0, -wy), a_rot)
    if not on_table:
        base = (ax + ox, ay_w + oy)
    aligner = {"id": "ALIGNER", "x": ax + ox, "y": ay_w + oy, "z": az_w - ALIGNER["wafer_z"],
               "rot": a_rot, "wafer": (ax, ay_w, az_w), "head": a_head, "table": base, "on_team_table": on_table,
               "enabled": P["aligner_pos"] != "none"}

    ffu = {"id": "FFU", "x": 0.0, "y": yE, "z": z0 + F["ffu_bar_z"] - FFU["z_lo"], "rot": 0.0}

    # stations: wafer centre + approach heading
    st = {}
    for f in foups:
        zs = [f["z"] + FOUP["slot1"] + i * FOUP["pitch"] + FOUP["t"] for i in range(FOUP["slots"])]
        st[f["id"]] = {"c": (f["x"], f["y_dock"]), "head": -90.0, "z": zs[12], "z_all": (zs[0], zs[-1]),
                       "entry_y": y_fi, "kind": "foup"}
    st["ALIGNER"] = {"c": aligner["wafer"][:2], "z": az_w, "kind": "aligner", "head": a_head}
    for ll in ("LL1", "LL2"):
        c = CLUSTER[ll]
        st[ll] = {"c": c[:2], "head": 90.0, "z": c[2], "entry_y": y_ri, "kind": "ll"}

    lay = {
        "version": VERSION, "params": P, "fixed": FIXED,
        "frame": {"W": W, "D": D, "H": F["H"], "W_in": W_in, "D_in": D_in, "D_team": F["D_team"],
                  "x": 0.0, "y": yE, "z": z0, "prof": F["prof"], "ffu_bar_z": F["ffu_bar_z"],
                  "lpm_x": xs, "bay": bay, "front_panel_t": F["front_panel_t"], "panel_t": F["panel_t"],
                  "ll_x": [CLUSTER["LL1"][0], CLUSTER["LL2"][0]], "ll_z": CLUSTER["LL1"][2] - z0,
                  "rear_win": dict(TEAM["rear_win"]), "front_win": dict(TEAM["front_win"]),
                  "raised_floor_z": TEAM["raised_floor_z"], "housing": TEAM["file"]},
        "robot": {"base": (bx, by, P["pedestal_h"]), "L1": robot.L1, "L2": robot.L2, "H": robot.H,
                  "k": robot.k, "dS": robot.dS, "stroke": robot.stroke, "twin": robot.twin,
                  "z_range": (robot.z_bot, robot.z_top), "swing_r": r_sw, "rot_offset": e_rot,
                  "elbow0": ROBOT["elbow0"], "wrist0": ROBOT["wrist0"], "a1_0": ROBOT["a1_0"],
                  "a2_0": ROBOT["a2_0"], "a3_0": ROBOT["a3_0"], "L1_0": ROBOT["L1"], "L2_0": ROBOT["L2"],
                  "housing_z0": ROBOT["housing_z0"], "housing_h": ROBOT["housing_h"],
                  "wafer_z_top": ROBOT["wafer_z_top"]},
        "pedestal": {"x": bx, "y": by, "h": P["pedestal_h"]},
        "lpms": lpms, "foups": foups, "aligner": aligner, "ffu": ffu,
        "stations": st, "cluster": CLUSTER,
    }
    plan = plan_motion(lay, robot)
    lay["plan"] = plan
    lay["checks"] = run_checks(lay, robot, plan)
    return lay


def frame_members(lay):
    """aluminium profile list: (name, axis, (x, y, z) min corner in world mm, length)"""
    fr = lay["frame"]
    W, D, Hh, p = fr["W"], fr["D"], fr["H"], fr["prof"]
    X0, Y0, Z0 = fr["x"] - W / 2, fr["y"] - D / 2, fr["z"]
    out = []

    def add(name, length, axis, x, y, z):
        out.append((name, axis, (round(X0 + x, 2), round(Y0 + y, 2), round(Z0 + z, 2)), round(length, 2)))

    def ring(tag, z):
        add(f"X{tag}_F", W, "x", 0, 0, z)
        add(f"X{tag}_R", W, "x", 0, D - p, z)
        add(f"Y{tag}_L", D - 2 * p, "y", 0, p, z)
        add(f"Y{tag}_R", D - 2 * p, "y", W - p, p, z)

    zb = fr["ffu_bar_z"] - p
    ring("B", 0)
    ring("T", zb)
    ring("U", Hh - p)
    for n, (x, y) in {"FL": (0, 0), "FR": (W - p, 0), "RL": (0, D - p), "RR": (W - p, D - p)}.items():
        add(f"V_{n}", zb - p, "z", x, y, p)
        add(f"UV_{n}", Hh - p - (zb + p), "z", x, y, zb + p)
    for n, x in (("L", W / 2 - 587.5), ("R", W / 2 + 557.5)):
        add(f"FFU_BAR_Y{n}", D - 2 * p, "y", x, p, zb)
    add("LS_BAR_1", D - 2 * p, "y", 0, p, 100)
    add("RS_BAR_1", D - 2 * p, "y", W - p, p, 100)
    fw = fr["front_win"]
    edges = sorted({round(x, 1) for xc in fr["lpm_x"] for x in (xc - LPM["pitch"] / 2, xc + LPM["pitch"] / 2)})
    posts = [x for x in edges if -fr["W_in"] / 2 + 5 < x < fr["W_in"] / 2 - 5]
    for i, x in enumerate(posts):
        add(f"F_POST_{i+1}", fw["z1"] - p, "z", x + W / 2 - p / 2, 0, p)
    add("F_BAR_LO", W - 2 * p, "x", p, 0, fw["z0"] - p)
    add("F_BAR_HI", W - 2 * p, "x", p, 0, fw["z1"])
    rw = fr["rear_win"]
    add("R_BAR_LO", W - 2 * p, "x", p, D - p, rw["z0"] - p)
    add("R_BAR_HI", W - 2 * p, "x", p, D - p, rw["z1"])
    k = 1
    for xl in fr["ll_x"]:
        for x in (xl - rw["half_w"] - p, xl + rw["half_w"]):
            add(f"R_POST_{k}", rw["z0"] - 2 * p, "z", x + W / 2, D - p, p)
            k += 1
    return out


# ---------------------------------------------------------------- motion plan (ATM robot)
SPEED = {"rot": 240.0, "lin": 700.0, "z": 250.0}     # deg/s, mm/s, mm/s (display values)


def plan_motion(lay, robot):
    """Keyframes (t, a1, a2, a3, z, carry) for one wafer: FOUP1 -> aligner -> LL1 ... LL2 -> FOUP1"""
    st = lay["stations"]
    r_sw, e = robot.swing_radius()
    frames = []
    state = {"t": 0.0, "q": None, "z": None, "carry": False, "elbow": +1 if robot.bx <= 0 else -1}

    def wafer_home(head):
        return (robot.bx + e * math.cos(math.radians(head)), robot.by + e * math.sin(math.radians(head)))

    def solve(c, head):
        for el in (state["elbow"], -state["elbow"]):
            q = robot.ik(c[0], c[1], head, el)
            if q is not None:
                state["elbow"] = el
                return q
        return None

    fr = lay["frame"]
    box = (-fr["W_in"] / 2, fr["y"] - fr["D_in"] / 2, fr["W_in"] / 2, fr["y"] + fr["D_in"] / 2)
    al = lay["aligner"]["wafer"]
    al_c = (lay["aligner"]["x"], lay["aligner"]["y"])     # aligner body centre
    a_top = lay["aligner"]["z"] + ALIGNER["top"]

    def pick_elbow(pts, head):
        best = None
        for el in (+1, -1):
            score = 1e9
            for c in pts:
                q = robot.ik(c[0], c[1], head, el)
                if q is None:
                    score = -1e9
                    break
                E, Wp, _ = robot.fk(*q)
                d_al = min(math.hypot(p[0] - al_c[0], p[1] - al_c[1]) for p in
                           _seg_pts((robot.bx, robot.by), E) + _seg_pts(E, Wp))
                score = min(score, E[0] - box[0], box[2] - E[0], E[1] - box[1], box[3] - E[1],
                            d_al - 230)
            if best is None or score > best[0]:
                best = (score, el)
        return best[1]

    def push(q, z, dt, label, station=None):
        state["t"] += dt
        frames.append({"t": round(state["t"], 3), "q": [round(v, 3) for v in q], "z": round(z, 2),
                       "carry": state["carry"], "label": label, "station": station})
        state["q"], state["z"] = q, z

    def move_lin(c_from, c_to, head, z, label, station=None, n=12, quiet=False):
        dist = math.hypot(c_to[0] - c_from[0], c_to[1] - c_from[1])
        saved = state["elbow"]
        qs = []
        for i in range(1, n + 1):
            f = i / n
            c = (c_from[0] + (c_to[0] - c_from[0]) * f, c_from[1] + (c_to[1] - c_from[1]) * f)
            q = solve(c, head)
            if q is None:
                state["elbow"] = saved
                if not quiet:
                    frames.append({"t": state["t"], "error": f"{label}: 도달 불가", "station": station})
                return False
            qs.append(q)
        for q in qs:
            push(q, z, dist / n / SPEED["lin"], label, station)
        return True

    def rotate_to(head, z, label):
        h0 = state["q"][2]
        dh = _wrap(head - h0)
        n = max(2, int(abs(dh) / 15))
        for i in range(1, n + 1):
            h = h0 + dh * i / n
            q = solve(wafer_home(h), h)
            push(q, z, abs(dh) / n / SPEED["rot"], label)

    def zmove(z, label, station=None):
        dz = abs(z - state["z"])
        push(state["q"], z, max(0.05, dz / SPEED["z"]), label, station)

    def move_joint(c_to, head, z, label, station=None, n=10):
        q1 = solve(c_to, head)
        if q1 is None:
            frames.append({"t": state["t"], "error": f"{label}: 도달 불가", "station": station})
            return False
        q0 = state["q"]
        dq = [_wrap(b - a) for a, b in zip(q0, q1)]
        T = max(abs(d) for d in dq) / SPEED["rot"] + 0.05
        for i in range(1, n + 1):
            f = i / n
            f = f * f * (3 - 2 * f)
            push([a + d * f for a, d in zip(q0, dq)], z, T / n, label, station)
        state["q"] = q1
        return True

    def visit(name, action):
        s = st[name]
        head = s["head"]
        zc = s["z"]
        z_lo, z_hi = zc - 6, zc + 6
        z_in = z_lo if action == "pick" else z_hi
        z_out = z_hi if action == "pick" else z_lo
        c_home = wafer_home(head)
        # travel above the aligner (hand + wafer clear its top) when the station allows, then drop at the entry
        z_pass = a_top + 20.0
        z_tr = z_pass if (name != "ALIGNER" and z_in < z_pass <= robot.z_top - 6) else z_in
        rotate_to(head, state["z"], f"{name} 방향 회전")
        zmove(z_tr, f"{name} 높이 맞춤")
        cx, cy = s["c"]
        ux, uy = math.cos(math.radians(head)), math.sin(math.radians(head))
        if s["kind"] == "foup":
            L_app = abs(cy - (s["entry_y"] + 150 + _clr()))
        elif s["kind"] == "ll":
            L_app = abs(cy - (s["entry_y"] - 150 - _clr()))
        else:
            L_app = 160.0 if abs(cy - robot.by) > 200 else 60.0
        pre = (cx - ux * L_app, cy - uy * L_app)
        state["elbow"] = pick_elbow([(cx, cy), pre, c_home], head)
        ok = move_lin(c_home, pre, head, z_tr, f"{name} 접근", name, quiet=True) or move_joint(pre, head, z_tr, f"{name} 접근", name)
        if ok and z_tr != z_in:
            zmove(z_in, f"{name} 높이 맞춤", name)
        ok = ok and move_lin(pre, (cx, cy), head, z_in, f"{name} 진입", name)
        if not ok:
            return False
        zmove(z_out, f"{name} {'집기' if action == 'pick' else '놓기'}", name)
        state["carry"] = action == "pick"
        frames[-1]["carry"] = state["carry"]
        move_lin((cx, cy), pre, head, z_out, f"{name} 후퇴", name)
        z_back = z_tr if z_tr != z_in else z_out
        if z_back != z_out:
            zmove(z_back, f"{name} 후퇴", name)
        move_lin(pre, c_home, head, z_back, f"{name} 후퇴", name, quiet=True) or move_joint(c_home, head, z_back, f"{name} 후퇴", name)
        return True

    # start: home facing FOUP1
    h0 = st["FOUP1"]["head"]
    q0 = solve(wafer_home(h0), h0)
    state["q"], state["z"] = q0, st["FOUP1"]["z"] + 6
    frames.append({"t": 0.0, "q": [round(v, 3) for v in q0], "z": state["z"], "carry": False, "label": "대기"})
    segs = []
    seq = (("FOUP1", "pick"), ("ALIGNER", "place"), ("ALIGNER", "pick"), ("LL1", "place"),
           ("LL2", "pick"), ("FOUP1", "place"))
    if not lay["aligner"].get("enabled", True):
        seq = tuple(s for s in seq if s[0] != "ALIGNER")
    for name, act in seq:
        t_start = state["t"]
        if name == "ALIGNER" and act == "pick":
            push(state["q"], state["z"], 3.0, "얼라이너 노치 정렬", "ALIGNER")   # align dwell
        ok = visit(name, act)
        segs.append({"station": name, "action": act, "t0": round(t_start, 3), "t1": round(state["t"], 3), "ok": ok})
        if not ok:
            break
    return {"frames": frames, "segments": segs, "speed": SPEED, "hand": robot.hand}


def _wrap(a):
    return (a + 180.0) % 360.0 - 180.0


# ---------------------------------------------------------------- checks (DMU)
def _seg_pts(p, q, n=6):
    return [(p[0] + (q[0] - p[0]) * i / n, p[1] + (q[1] - p[1]) * i / n) for i in range(n + 1)]


def run_checks(lay, robot, plan):
    R = ROBOT
    fr = lay["frame"]
    # walls at wafer height in the team housing: side panels/doors (x = +-W/2, no side bars there),
    # front panel inner face (front posts sit between the LPM windows), rear wafer-slit bars (inner face)
    y_fi, y_ri = fr["y"] - fr["D"] / 2, fr["y"] + fr["D_in"] / 2
    x_l, x_r = fr["x"] - fr["W"] / 2, fr["x"] + fr["W"] / 2
    st = lay["stations"]
    checks = []

    def add(group, name, value, crit, ok, note=""):
        checks.append({"group": group, "name": name, "value": value, "crit": crit, "ok": bool(ok), "note": note})

    # 1. reach
    al_on = lay["aligner"].get("enabled", True)
    for name in ("FOUP1", "FOUP2") + (("ALIGNER",) if al_on else ()) + ("LL1", "LL2"):
        c = st[name]["c"]
        d = math.hypot(c[0] - robot.bx, c[1] - robot.by)
        add("리치", f"{name} 웨이퍼 중심 거리", f"{d:.0f} mm", f"≤ {robot.reach - 10:.0f} mm",
            d <= robot.reach - 10)

    # 2. z range
    zr = (robot.z_bot, robot.z_top)
    for name in ("FOUP1", "FOUP2"):
        lo, hi = st[name]["z_all"]
        add("Z 범위", f"{name} 1~25번 슬롯", f"{lo:.0f}~{hi:.0f} mm",
            f"로봇 {zr[0]:.0f}~{zr[1]:.0f}", lo - 6 >= zr[0] and hi + 6 <= zr[1])
    for name in (("ALIGNER",) if al_on else ()) + ("LL1", "LL2"):
        z = st[name]["z"]
        add("Z 범위", f"{name} 전달 높이", f"{z:.0f} mm", f"로봇 {zr[0]:.0f}~{zr[1]:.0f}",
            z - 6 >= zr[0] and z + 6 <= zr[1])
    # FOUP slots must pass through the team front-panel LPM window (447 x 855): blade ~10 mm under, wafer +5 over
    fw = fr["front_win"]; w_lo, w_hi = fr["z"] + fw["z0"], fr["z"] + fw["z1"]
    for name in ("FOUP1", "FOUP2"):
        lo, hi = st[name]["z_all"]
        mg = min((lo - 10) - w_lo, w_hi - (hi + 5))
        add("Z 범위", f"{name} 정면 창 통과 (로드포트 높이)", f"{mg:.0f} mm 여유", f"창 {w_lo:.0f}~{w_hi:.0f} · ≥ 5 mm", mg >= 5)
    # team rear panel has 336 x 51 wafer slits: wafer + blade (about 10 mm under the wafer) must fit
    rw = fr["rear_win"]; s_lo, s_hi = fr["z"] + rw["z0"], fr["z"] + rw["z1"]
    for name in ("LL1", "LL2"):
        z = st[name]["z"]
        mg = min((z - 10) - s_lo, s_hi - (z + 5))
        add("Z 범위", f"{name} 뒷면 슬릿 통과", f"{mg:.0f} mm 여유", f"슬릿 {s_lo:.0f}~{s_hi:.0f} · ≥ 5 mm", mg >= 5)

    # 3. robot top vs FFU, and swing envelope vs walls
    top = robot.bz + R["top_z"] + robot.dS
    ffu_bot = fr["z"] + fr["ffu_bar_z"]
    add("간섭", "로봇 최고점 vs FFU 하면", f"{ffu_bot - top:.0f} mm 여유", f"≥ {_clr():.0f} mm", ffu_bot - top >= _clr())
    rf = fr["z"] + fr["raised_floor_z"]
    zmin = min(f["z"] for f in plan["frames"] if "q" in f) + R["link_zband"][0]
    add("간섭", "로봇 링크 하면 vs 타공 바닥", f"{zmin - rf:.0f} mm 여유", f"바닥 {rf:.0f} · ≥ {_clr():.0f} mm", zmin - rf >= _clr())
    r_sw = lay["robot"]["swing_r"]
    m_f, m_r = (robot.by - r_sw) - y_fi, y_ri - (robot.by + r_sw)
    m_s = min((robot.bx - r_sw) - x_l, x_r - (robot.bx + r_sw))
    add("간섭", "선회 반경 vs 앞·뒤 벽", f"{min(m_f, m_r):.0f} mm 여유 (R{r_sw:.0f})", f"≥ {_clr():.0f} mm",
        min(m_f, m_r) >= _clr() - 0.5,
        "EFEM 내부 깊이는 이 값으로 자동 결정" if fr["D"] > fr["D_team"] else "")
    add("간섭", "선회 반경 vs 옆벽", f"{m_s:.0f} mm 여유", f"≥ {_clr():.0f} mm", m_s >= _clr() - 0.5)

    # 4. sampled poses of the plan vs walls / aligner
    al = lay["aligner"]
    ab = ALIGNER["body"]
    cs = [_rot(c, al["rot"]) for c in ((ab[0], ab[1]), (ab[2], ab[1]), (ab[2], ab[3]), (ab[0], ab[3]))]
    a_rect = (al["x"] + min(c[0] for c in cs), al["y"] + min(c[1] for c in cs),
              al["x"] + max(c[0] for c in cs), al["y"] + max(c[1] for c in cs))
    a_ztop = al["z"] + ALIGNER["top"]
    opens_f = [(x - fr["front_win"]["half_w"], x + fr["front_win"]["half_w"]) for x in fr["lpm_x"]]
    opens_r = [(x - fr["rear_win"]["half_w"], x + fr["rear_win"]["half_w"]) for x in fr["ll_x"]]
    face = CLUSTER["efem_face_y"]
    worst = {"wall": (1e9, ""), "aligner": (1e9, "")}
    hits = []
    for f in plan["frames"]:
        if "q" not in f:
            continue
        E, Wp, C = robot.fk(*f["q"])
        B = (robot.bx, robot.by)
        z = f["z"]
        links = [(B, E, R["w1"]), (E, Wp, R["w2"])]
        hand = [(Wp, C, R["wh"])]
        # links stay inside the box (the rear wafer slits are only 51 mm high: hand + wafer only)
        for p, q, w in links:
            for pt in _seg_pts(p, q):
                m = min(pt[1] - w - y_fi, pt[0] - w - x_l, x_r - pt[0] - w, y_ri - pt[1] - w)
                if m < worst["wall"][0]:
                    worst["wall"] = (m, f["label"])
        # hand + wafer may pass through openings only
        for p, q, w in hand + [(C, C, 150.0)]:
            for pt in _seg_pts(p, q):
                ok_front = any(a <= pt[0] - w and pt[0] + w <= b for a, b in opens_f)
                ok_rear = any(a <= pt[0] - w and pt[0] + w <= b for a, b in opens_r)
                m = min(pt[0] - w - x_l, x_r - pt[0] - w)
                if not ok_front:
                    m = min(m, pt[1] - w - y_fi)
                if not ok_rear:
                    m = min(m, y_ri - pt[1] - w)
                elif w < 100:
                    m = min(m, face - pt[1] - w if pt[1] < face - 60 else 1e9)
                if m < worst["wall"][0]:
                    worst["wall"] = (m, f["label"])
        # aligner body (ignored for hand/wafer while working on the aligner)
        parts = [] if not al_on else links + ([] if f.get("station") == "ALIGNER" else hand + [(C, C, 150.0)])
        for j, (p, q, w) in enumerate(parts):
            zl = z + (R["link_zband"][0] if j < len(links) else -15.0)   # links hang below the wafer, hand/wafer do not
            if zl > a_ztop:
                continue
            for pt in _seg_pts(p, q):
                dx = max(a_rect[0] - pt[0], 0, pt[0] - a_rect[2])
                dy = max(a_rect[1] - pt[1], 0, pt[1] - a_rect[3])
                m = math.hypot(dx, dy) - w if (dx or dy) else -w
                if m < worst["aligner"][0]:
                    worst["aligner"] = (m, f["label"] + ("" if j < len(links) else " · 핸드/웨이퍼"))
    if not al_on:
        worst["aligner"] = (1e9, "")
    for k, nm in (("wall", "동작 경로 vs EFEM 벽·기둥"),) + ((("aligner", "동작 경로 vs 얼라이너"),) if al_on else ()):
        m, lab = worst[k]
        ok = m >= 0
        if not ok:
            hits.append(lab)
        add("간섭", nm, f"최소 {m:.0f} mm" + ("" if ok else f" ({lab})"), "≥ 0 mm (간섭 0건)", ok)
    errs = [f["error"] for f in plan["frames"] if "error" in f]
    add("동작", "반송 경로 계산", "완료" if not errs else errs[0], "모든 스테이션 도달", not errs)
    t_cycle = plan["frames"][-1]["t"] if plan["frames"] else 0
    add("동작", "ATM 1장 왕복 시간 (표시용 속도)", f"{t_cycle:.1f} s", "참고값", True)
    return {"items": checks, "n_fail": sum(1 for c in checks if not c["ok"]),
            "min_clear": round(min(worst["wall"][0], worst["aligner"][0]), 1),
            "interference": sum(1 for c in checks if c["group"] == "간섭" and not c["ok"])}


if __name__ == "__main__":
    import sys
    lay = build_layout({})
    for c in lay["checks"]["items"]:
        print(("OK " if c["ok"] else "NG ") + c["group"], c["name"], c["value"], c["crit"], c["note"])
    print("frame", lay["frame"]["W"], lay["frame"]["D"], "robot", lay["robot"]["base"], "swing", lay["robot"]["swing_r"])
    print("frames", len(lay["plan"]["frames"]), lay["elapsed_s"], "s")
