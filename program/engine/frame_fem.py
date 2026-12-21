"""Frame structural analysis + automatic reinforcement + BOM / CATIA / NFX export.

Taken from the teammate's program EFEM_Frame_Auto.py (TriFab team 3, "EFEM 프레임 자동 산출 + 구조해석·자동 보강"),
sections 3) and 4), unchanged except that the frame size now comes from this configurator's layout
(see frame_from_layout below) instead of the teammate's own sizing rules, which used the older parts
(robot v10 reach 510, LPM RV201F07N, frame 1380x700x1820).

Model: 3D beam frame on the profile centre lines (rigid joints), lower / middle / upper rings, 4 posts,
robot base member, FFU cross member; loads = member + panel self weight, FFU on the top ring, robot weight
+ horizontal motion load at the robot node, LPM load at the front mid-height corners; 6 casters.
"""
from __future__ import annotations
import csv, math
from pathlib import Path

FIXED = {"ffu": {"name": "FFU EP01-FFU-000 (1175×650)", "mass": 70.0}}

# 알루미늄 프로파일 단면 (카탈로그 근사값 - 사용하는 제품 값으로 교체할 것)
SECTIONS = {
    "30x30": {"A": 330.0, "I": 27000.0, "J": 8000.0, "c": 15.0},
    "40x40": {"A": 560.0, "I": 90000.0, "J": 25000.0, "c": 20.0},
    # 40x80 corner post, 80 side along X (EFEM width): item Profile 8 80x40 (A 8.24 cm², I 54.69 / 15.32 cm⁴)
    # Iy = bending for local-z deflection (= X for vertical members), Iz = local-y (= Y)
    "40x80": {"A": 824.0, "I": 153200.0, "Iy": 546900.0, "Iz": 153200.0, "J": 40000.0, "c": 40.0, "cy": 40.0, "cz": 20.0},
}
MAT = {"E": 69000.0, "G": 26000.0, "rho": 2.7e-6, "g": 9.81, "allow": 70.0}  # N, mm, MPa, kg/mm3

# ===========================================================================
# 3) 3D 프레임 구조해석 (보 요소, 강절점)
# ===========================================================================
try:
    import numpy as _np
except Exception:          # numpy가 없으면 순수 파이썬으로 푼다 (느림)
    _np = None


def _solve(K, F):
    if _np is not None:
        return list(_np.linalg.solve(_np.array(K), _np.array(F)))
    n = len(F)
    A = [row[:] + [F[i]] for i, row in enumerate(K)]
    for c in range(n):
        piv = max(range(c, n), key=lambda r_: abs(A[r_][c]))
        if abs(A[piv][c]) < 1e-12:
            raise ValueError("구조가 불안정합니다 (지지 조건 확인)")
        A[c], A[piv] = A[piv], A[c]
        pv = A[c][c]
        for r_ in range(c + 1, n):
            f = A[r_][c] / pv
            if f:
                rowc, rowr = A[c], A[r_]
                for k in range(c, n + 1):
                    rowr[k] -= f * rowc[k]
    x = [0.0] * n
    for c in range(n - 1, -1, -1):
        s = A[c][n] - sum(A[c][k] * x[k] for k in range(c + 1, n))
        x[c] = s / A[c][c]
    return x


class Frame:
    def __init__(self):
        self.nodes = []      # (x,y,z)
        self.idx = {}
        self.lines = []      # (p1, p2, tag, section)
        self.members = []    # (i, j, tag, section)
        self.loads = {}      # node -> [fx,fy,fz]
        self.supports = set()

    def node(self, x, y, z):
        key = (round(x, 3), round(y, 3), round(z, 3))
        if key not in self.idx:
            self.idx[key] = len(self.nodes)
            self.nodes.append(key)
        return self.idx[key]

    def line(self, a, b, tag, sec):
        self.node(*a); self.node(*b)
        self.lines.append((a, b, tag, sec))

    def build_members(self):
        self.members = []
        for a, b, tag, sec in self.lines:
            ax, ay, az = a; bx, by, bz = b
            L2 = (bx - ax) ** 2 + (by - ay) ** 2 + (bz - az) ** 2
            on = []
            for i, (x, y, z) in enumerate(self.nodes):
                t = ((x - ax) * (bx - ax) + (y - ay) * (by - ay) + (z - az) * (bz - az)) / L2
                if -1e-9 <= t <= 1 + 1e-9:
                    px, py, pz = ax + t * (bx - ax), ay + t * (by - ay), az + t * (bz - az)
                    if (px - x) ** 2 + (py - y) ** 2 + (pz - z) ** 2 < 1e-4:
                        on.append((t, i))
            on.sort()
            for (t1, i1), (t2, i2) in zip(on, on[1:]):
                if i1 != i2:
                    self.members.append((i1, i2, tag, sec))

    def add_load(self, n, fx=0.0, fy=0.0, fz=0.0):
        l = self.loads.setdefault(n, [0.0, 0.0, 0.0])
        l[0] += fx; l[1] += fy; l[2] += fz

    def length(self, m):
        (x1, y1, z1), (x2, y2, z2) = self.nodes[m[0]], self.nodes[m[1]]
        return math.sqrt((x2 - x1) ** 2 + (y2 - y1) ** 2 + (z2 - z1) ** 2)

    def solve(self):
        E, G = MAT["E"], MAT["G"]
        n = len(self.nodes) * 6
        K = [[0.0] * n for _ in range(n)]
        cache = []
        for m in self.members:
            i, j, tag, secn = m
            S = SECTIONS[secn]
            A, I, J = S["A"], S["I"], S["J"]
            (x1, y1, z1), (x2, y2, z2) = self.nodes[i], self.nodes[j]
            L = self.length(m)
            cx, cy, cz = (x2 - x1) / L, (y2 - y1) / L, (z2 - z1) / L
            ref = (1.0, 0.0, 0.0) if abs(cz) > 0.9 else (0.0, 0.0, 1.0)
            # 국부 y = ref × x, 국부 z = x × y
            yx, yy, yz = ref[1] * cz - ref[2] * cy, ref[2] * cx - ref[0] * cz, ref[0] * cy - ref[1] * cx
            nn = math.sqrt(yx * yx + yy * yy + yz * yz); yx, yy, yz = yx / nn, yy / nn, yz / nn
            zx, zy, zz = cy * yz - cz * yy, cz * yx - cx * yz, cx * yy - cy * yx
            Rm = [[cx, cy, cz], [yx, yy, yz], [zx, zy, zz]]
            k = [[0.0] * 12 for _ in range(12)]
            EA, GJ = E * A / L, G * J / L
            def put(r_, c_, v):
                k[r_][c_] += v
            # 축, 비틀림
            for (p_, q_), v in (((0, 0), EA), ((6, 6), EA), ((0, 6), -EA), ((6, 0), -EA),
                                ((3, 3), GJ), ((9, 9), GJ), ((3, 9), -GJ), ((9, 3), -GJ)):
                put(p_, q_, v)
            # 국부 y 방향 처짐 (z축 회전) / 국부 z 방향 처짐 (y축 회전)
            for (v_, th, s) in ((1, 5, 1.0), (2, 4, -1.0)):
                Ib = S.get("Iz", I) if v_ == 1 else S.get("Iy", I)
                a1, a2, a3, a4 = 12 * E * Ib / L ** 3, 6 * E * Ib / L ** 2, 4 * E * Ib / L, 2 * E * Ib / L
                put(v_, v_, a1); put(v_ + 6, v_ + 6, a1); put(v_, v_ + 6, -a1); put(v_ + 6, v_, -a1)
                put(v_, th, s * a2); put(th, v_, s * a2); put(v_, th + 6, s * a2); put(th + 6, v_, s * a2)
                put(v_ + 6, th, -s * a2); put(th, v_ + 6, -s * a2); put(v_ + 6, th + 6, -s * a2); put(th + 6, v_ + 6, -s * a2)
                put(th, th, a3); put(th + 6, th + 6, a3); put(th, th + 6, a4); put(th + 6, th, a4)
            T = [[0.0] * 12 for _ in range(12)]
            for b in range(4):
                for r_ in range(3):
                    for c_ in range(3):
                        T[3 * b + r_][3 * b + c_] = Rm[r_][c_]
            # kg = T^T k T
            kT = [[sum(k[r_][q] * T[q][c_] for q in range(12) if T[q][c_] != 0.0) for c_ in range(12)] for r_ in range(12)]
            kg = [[sum(T[q][r_] * kT[q][c_] for q in range(12) if T[q][r_] != 0.0) for c_ in range(12)] for r_ in range(12)]
            dofs = [6 * i + d for d in range(6)] + [6 * j + d for d in range(6)]
            for a in range(12):
                Ka = K[dofs[a]]
                for b in range(12):
                    Ka[dofs[b]] += kg[a][b]
            cache.append((k, T, dofs, S))
        F = [0.0] * n
        for nd, (fx, fy, fz) in self.loads.items():
            F[6 * nd] += fx; F[6 * nd + 1] += fy; F[6 * nd + 2] += fz
        fixed = set()
        for s in self.supports:
            fixed.update(6 * s + d for d in range(3))
        free = [d for d in range(n) if d not in fixed]
        Kf = [[K[a][b] for b in free] for a in free]
        self._Kf, self._free = Kf, free          # kept for the modal analysis (first natural frequency)
        Ff = [F[a] for a in free]
        uf = _solve(Kf, Ff)
        u = [0.0] * n
        for d, v in zip(free, uf):
            u[d] = float(v)
        # 부재 응력
        smax = 0.0; mstress = []; mforce = []
        for (k, T, dofs, S) in cache:
            ug = [u[d] for d in dofs]
            ul = [sum(T[r_][c_] * ug[c_] for c_ in range(12)) for r_ in range(12)]
            f = [sum(k[r_][c_] * ul[c_] for c_ in range(12)) for r_ in range(12)]
            Iy_, Iz_, cy_, cz_ = S.get("Iy", S["I"]), S.get("Iz", S["I"]), S.get("cy", S["c"]), S.get("cz", S["c"])
            s1 = abs(f[0]) / S["A"] + abs(f[4]) * cy_ / Iy_ + abs(f[5]) * cz_ / Iz_
            s2 = abs(f[6]) / S["A"] + abs(f[10]) * cy_ / Iy_ + abs(f[11]) * cz_ / Iz_
            s = max(s1, s2); mstress.append(s); smax = max(smax, s)
            # end forces for the result view: axial N (tension +), bending My / Mz at the worse end [N, N·mm]
            e = 0 if s1 >= s2 else 6
            mforce.append((-f[0] if e == 0 else f[6], abs(f[e + 4]), abs(f[e + 5])))
        self._u = u
        disp = [math.sqrt(u[6 * i] ** 2 + u[6 * i + 1] ** 2 + u[6 * i + 2] ** 2) for i in range(len(self.nodes))]
        return {"u": u, "disp": disp, "stress": mstress, "smax": smax, "forces": mforce}

    def modal(self, self_weight=True, n_modes=3, shapes=False):
        """lowest natural frequencies [Hz]: lumped mass from the gravity loads (kg = -Fz / g) + member mass when
        self weight is off. Units N, mm, t. Rotational inertia m*(50 mm)^2 per node (only to keep M invertible)."""
        if _np is None or not hasattr(self, "_Kf"):
            return []
        g = 9.81
        m = [0.0] * len(self.nodes)
        for nd, (fx, fy, fz) in self.loads.items():
            if fz < 0:
                m[nd] += -fz / g / 1000.0
        if not self_weight:
            for mm in self.members:
                w = SECTIONS[mm[3]]["A"] * self.length(mm) * MAT["rho"] / 1000.0
                m[mm[0]] += w / 2; m[mm[1]] += w / 2
        mv = []
        for d in self._free:
            mi = max(m[d // 6], 1e-6)
            mv.append(mi if d % 6 < 3 else mi * 2500.0)
        s = 1.0 / _np.sqrt(_np.array(mv))
        A = _np.array(self._Kf) * s[:, None] * s[None, :]
        if not shapes:
            lam = _np.linalg.eigvalsh(A)
            lam = lam[lam > 1e-6][:n_modes]
            return [float(_np.sqrt(l) / (2 * math.pi)) for l in lam]
        lam, V = _np.linalg.eigh(A)
        out = []
        for i in _np.where(lam > 1e-6)[0][:n_modes]:
            phi = V[:, i] * s                       # back to physical dofs
            sh = [[0.0, 0.0, 0.0] for _ in self.nodes]
            for d, v in zip(self._free, phi):
                if d % 6 < 3:
                    sh[d // 6][d % 6] = float(v)
            mx = max(math.sqrt(a * a + b * b + c * c) for a, b, c in sh) or 1.0
            out.append({"f": float(_np.sqrt(lam[i]) / (2 * math.pi)),
                        "shape": [[round(a / mx, 4), round(b / mx, 4), round(c / mx, 4)] for a, b, c in sh]})
        return out

    def weight(self):
        return sum(SECTIONS[m[3]]["A"] * self.length(m) for m in self.members) * MAT["rho"]


REINFORCE = {
    "brace": "측면 대각 브레이스 추가",
    "robot_grid": "로봇 바닥 보강재 추가",
    "upgrade": "프로파일 단면 상향 (30×30 → 40×40)",
    "ffu_grid": "FFU 지지 가로재 추가",
    "robot_foot": "로봇 하부 레벨링 풋 추가",
    "rear_brace": "후면 X 브레이스 (로드락 슬릿 위·아래)",
    "side_knee": "측면 코너 니브레이스 (도어 개구 바깥)",
    "ffu_ring": "FFU 받침 링 (FFU 테두리 아래)",
    "post_4080": "모서리 기둥 40×80 (폭 방향 80)",
    "front_top": "전면 상부 띠 브레이스 (LPM 창 위)",
}
# 개구부를 막는 보강 (12/18 재희: 좌우 도어, 후면 로드락 슬릿, 전면 LPM 창, 상단 FFU 개구)
#  - 측면 대각 브레이스(brace): 좌우 도어(z 131–1469, 깊이 전체)를 막음 → 후보에서 뺌 (코너 니브레이스로 대체)
#  - FFU 지지 가로재(ffu_grid): FFU 개구(바람 길) 한가운데를 가로지름 → FFU 테두리 받침 링으로 대체
#  - 후면 X 브레이스는 로드락 슬릿 띠(팀 R_BAR 910 / 990 사이)를 비워 둠, 전면은 LPM 창이라 보강 없음
BLOCKING = {"brace", "ffu_grid"}
DEFAULT_CANDIDATES = [k for k in REINFORCE if k not in BLOCKING]
KNEE = 250.0            # 코너 니브레이스 다리 길이 [mm] (팀 프레임 BRX_LK/RK 170보다 조금 큼: 12/18 10 Hz 기준용)
LL_BAND_TEAM = (910.0, 1021.0)   # 후면 로드락 슬릿 띠 (팀 좌표 z, R_BAR_1 아래면 ~ R_BAR_2 윗면)
FFU_RING_TEAM = (573.0, 310.0)   # FFU 받침 바 중심 (팀 좌표 |x|, |y|)


def openings(sz):
    """금지 영역 (해석 좌표, 결과 창 반투명 표시용): name, axis-aligned box (x0,y0,z0,x1,y1,z1)"""
    p = sz["p"]; Wc, Dc, Hc = sz["W"] - p, sz["D"] - p, sz["H"] - p
    z0, z1 = LL_BAND_TEAM[0] - p / 2, LL_BAND_TEAM[1] - p / 2
    fx, fy = FFU_RING_TEAM
    lw = 223.5
    out = [("좌측 도어", (-4, 15, 116, 4, Dc - 15, 1454)), ("우측 도어", (Wc - 4, 15, 116, Wc + 4, Dc - 15, 1454)),
           ("후면 로드락 슬릿 띠", (15, Dc - 4, z0, Wc - 15, Dc + 4, z1)),
           ("상단 FFU 개구", (Wc / 2 - fx + 15, Dc / 2 - fy + 15, Hc - 4, Wc / 2 + fx - 15, Dc / 2 + fy - 15, Hc + 4))]
    for i, lx in enumerate(sz.get("lpm_x") or []):
        cx = Wc / 2 + lx - sz.get("cx", 0.0)
        out.append((f"전면 LPM{i + 1} 창", (cx - lw, -4, 260 - p / 2, cx + lw, 4, 1115 - p / 2)))
    return [{"name": n, "box": [round(v, 1) for v in b]} for n, b in out]
FOOT_KG = 1.5   # 레벨링 풋 1개 무게 (가정)


def build_frame(sz, loads, applied=()):
    """산출된 치수와 보강 목록으로 해석 모델을 만든다."""
    p = sz["p"]
    sec = "40x40" if ("upgrade" in applied or sz["profile"] == "40x40") else "30x30"
    Wc, Dc, Hc = sz["W"] - p, sz["D"] - p, sz["H"] - p
    xr = Wc / 2 + sz["robot"]["x"] - sz.get("cx", 0.0)
    yr = min(max(sz["robot"]["y"] + p / 2, 1.0), Dc - 1.0)
    zm = Hc * 0.45
    xf, yf = Wc / 2, Dc / 2
    fr = Frame()
    # 필요한 중간 절점
    fr.node(xr, 0, 0); fr.node(xr, Dc, 0); fr.node(xr, yr, 0)
    fr.node(xf, 0, Hc); fr.node(xf, Dc, Hc); fr.node(xf, yf, Hc)
    s = min(150.0, Wc / 4)
    if "robot_grid" in applied:
        for x in (xr - s, xr + s):
            if 1 < x < Wc - 1:
                fr.node(x, 0, 0); fr.node(x, Dc, 0); fr.node(x, yr, 0)
    if "ffu_grid" in applied:
        for x in (Wc / 4, 3 * Wc / 4):
            fr.node(x, 0, Hc); fr.node(x, Dc, Hc); fr.node(x, yf, Hc)
    C = [(0, 0), (Wc, 0), (Wc, Dc), (0, Dc)]
    for z in (0.0, zm, Hc):
        for (x1, y1), (x2, y2) in zip(C, C[1:] + C[:1]):
            fr.line((x1, y1, z), (x2, y2, z), "base", sec)
    for (x, y) in C:
        fr.line((x, y, 0), (x, y, Hc), "post" if "post_4080" in applied else "base", "40x80" if "post_4080" in applied else sec)
    fr.line((xr, 0, 0), (xr, Dc, 0), "robot_base", sec)
    fr.line((xf, 0, Hc), (xf, Dc, Hc), "ffu_cross", sec)
    if "brace" in applied:
        for x in (0.0, Wc):
            fr.line((x, 0, 0), (x, Dc, zm), "brace", sec)
            fr.line((x, Dc, 0), (x, 0, zm), "brace", sec)
    if "rear_brace" in applied:          # rear face: bars on both sides of the load-lock slit band + X in each bay
        zl, zh = LL_BAND_TEAM[0] + 15.0 - p / 2, LL_BAND_TEAM[1] - 15.0 - p / 2   # bar centre lines (team R_BAR_1 / R_BAR_2)
        fr.line((0, Dc, zl), (Wc, Dc, zl), "rear_brace", sec)
        fr.line((0, Dc, zh), (Wc, Dc, zh), "rear_brace", sec)
        for z0, z1 in ((0.0, zl), (zh, Hc)):
            fr.line((0, Dc, z0), (Wc, Dc, z1), "rear_brace", sec)
            fr.line((Wc, Dc, z0), (0, Dc, z1), "rear_brace", sec)
    if "front_top" in applied:           # front band above the LPM windows (z > 1115): bar + 4 X bays, windows stay open
        zb = 1115.0 + 15.0 - p / 2
        fr.line((0, 0, zb), (Wc, 0, zb), "front_top", sec)
        for i in range(4):
            x0, x1 = Wc * i / 4, Wc * (i + 1) / 4
            fr.line((x0, 0, zb), (x1, 0, Hc), "front_top", sec)
            fr.line((x1, 0, zb), (x0, 0, Hc), "front_top", sec)
    if "side_knee" in applied:           # side faces: short knee braces at the post corners only (door stays open)
        for x in (0.0, Wc):
            for y, dy in ((0.0, 1.0), (Dc, -1.0)):
                for z, dz in ((0.0, 1.0), (zm, 1.0), (zm, -1.0), (Hc, -1.0)):
                    fr.line((x, y, z + dz * KNEE), (x, y + dy * KNEE, z), "side_knee", sec)
    if "ffu_ring" in applied:            # FFU seat ring under the FFU edge (team FFU_BAR), opening stays clear
        fx, fy = FFU_RING_TEAM
        xl, xr2 = max(1.0, Wc / 2 - fx), min(Wc - 1.0, Wc / 2 + fx)
        yf2, yb = max(1.0, Dc / 2 - fy), min(Dc - 1.0, Dc / 2 + fy)
        for x in (xl, xr2):
            fr.line((x, 0, Hc), (x, Dc, Hc), "ffu_ring", sec)
        for y in (yf2, yb):
            fr.line((xl, y, Hc), (xr2, y, Hc), "ffu_ring", sec)
    if "robot_grid" in applied:
        xs = [x for x in (xr - s, xr + s) if 1 < x < Wc - 1]
        for x in xs:
            fr.line((x, 0, 0), (x, Dc, 0), "robot_grid", sec)
        if xs:
            fr.line((min(xs), yr, 0), (max(xs), yr, 0), "robot_grid", sec)
    if "ffu_grid" in applied:
        for x in (Wc / 4, 3 * Wc / 4):
            fr.line((x, 0, Hc), (x, Dc, Hc), "ffu_grid", sec)
        fr.line((Wc / 4, yf, Hc), (3 * Wc / 4, yf, Hc), "ffu_grid", sec)
    fr.build_members()

    g = MAT["g"]
    sw = loads.get("self_weight", True)
    # 부재 자중
    for m in (fr.members if sw else []):
        w = SECTIONS[m[3]]["A"] * fr.length(m) * MAT["rho"] * g
        fr.add_load(m[0], fz=-w / 2); fr.add_load(m[1], fz=-w / 2)
    # 패널 무게 (강성은 넣지 않고 무게만)
    rho = MAT["rho"]; t = sz["panels"]
    faces = [
        (sz["W"] * sz["H"] * t["t_front"], [(0, 0, 0), (Wc, 0, 0), (0, 0, Hc), (Wc, 0, Hc)]),
        (sz["W"] * sz["H"] * t["t_side"], [(0, Dc, 0), (Wc, Dc, 0), (0, Dc, Hc), (Wc, Dc, Hc)]),
        (sz["D"] * sz["H"] * t["t_side"], [(0, 0, 0), (0, Dc, 0), (0, 0, Hc), (0, Dc, Hc)]),
        (sz["D"] * sz["H"] * t["t_side"], [(Wc, 0, 0), (Wc, Dc, 0), (Wc, 0, Hc), (Wc, Dc, Hc)]),
        (sz["W"] * sz["D"] * t["t_top"], [(0, 0, Hc), (Wc, 0, Hc), (Wc, Dc, Hc), (0, Dc, Hc)]),
    ]
    panel_kg = 0.0
    for vol, pts in faces:
        m_ = vol * rho; panel_kg += m_
        for pt in (pts if sw else []):
            fr.add_load(fr.node(*pt), fz=-m_ * g / len(pts))
    # FFU: 테두리가 윗면에 얹힘 -> 앞뒤 가운데 절점 1/4씩, 네 모서리 1/8씩
    ffu_n = fr.node(xf, yf, Hc)
    Wf = loads["ffu_kg"] * g
    for y in (0.0, Dc):
        fr.add_load(fr.node(xf, y, Hc), fz=-Wf / 4)
    for (x, y) in C:
        fr.add_load(fr.node(x, y, Hc), fz=-Wf / 8)
    # 로봇: 바닥 가운데 절점에 무게 + 수평 동작 하중
    rob_n = fr.node(xr, yr, 0)
    fr.add_load(rob_n, fx=loads["robot_force"], fz=-loads["robot_kg"] * g)
    # LPM이 EFEM에 거는 하중: 전면 중간 높이 두 모서리
    for x in (0.0, Wc):
        fr.add_load(fr.node(x, 0, zm), fz=-loads["lpm_kg"] * g)
    # 캐스터 6개: 네 모서리 + 로봇 쪽 앞뒤
    for (x, y) in C + [(xr, 0), (xr, Dc)]:
        fr.supports.add(fr.node(x, y, 0))
    feet = []
    if "robot_foot" in applied:   # 로봇 바로 아래(와 보강재 교차점)에 바닥 지지
        feet = [rob_n]
        if "robot_grid" in applied:
            feet += [fr.node(x, yr, 0) for x in (xr - s, xr + s) if 1 < x < Wc - 1]
        fr.supports.update(feet)
    fr.meta = {"ffu_node": ffu_n, "robot_node": rob_n, "panel_kg": panel_kg, "sec": sec,
               "feet": feet, "extra_kg": FOOT_KG * len(feet),
               "Wc": Wc, "Dc": Dc, "Hc": Hc, "applied": tuple(applied), "loads": dict(loads)}
    return fr


def analyze(sz, loads, applied=()):
    fr = build_frame(sz, loads, applied)
    res = fr.solve()
    u = res["u"]
    rn = fr.meta["robot_node"]
    top = [i for i, n in enumerate(fr.nodes) if abs(n[2] - fr.meta["Hc"]) < 1e-6]
    fn = max(top, key=lambda i: abs(u[6 * i + 2]))     # 윗면(FFU 장착부)에서 가장 많이 처지는 점
    fr.meta["ffu_node"] = fn
    d_ffu = abs(u[6 * fn + 2])
    d_rob = res["disp"][rn]
    fk = fr.weight() + fr.meta["extra_kg"]
    return {"frame": fr, "res": res, "d_ffu": d_ffu, "d_robot": d_rob, "smax": res["smax"], "dmax": max(res["disp"]),
            "self_weight": loads.get("self_weight", True),
            "frame_kg": fk, "total_kg": fk + fr.meta["panel_kg"],
            "f": fr.modal(loads.get("self_weight", True)),
            "applied": tuple(applied)}


def _f1(a):
    f = a.get("f")
    if f is None:
        f = a["f"] = a["frame"].modal(a.get("self_weight", True))
    return f[0] if f else 0.0


def judge(a, crit):
    j = {"ffu": a["d_ffu"] <= crit["crit_ffu"], "robot": a["d_robot"] <= crit["crit_robot"],
         "stress": a["smax"] <= crit.get("crit_stress", MAT["allow"])}
    if crit.get("crit_f1", 0) > 0:          # 1st natural frequency (frame sway) >= target
        j["freq"] = _f1(a) >= crit["crit_f1"]
    return j


F1_SOURCE = "1차 고유진동수 ≥ 10 Hz: 팀 설정 목표 (공개 규격 출처 없음). 참고: ABB 로봇 제품 매뉴얼의 설치 기초 최소 공진 주파수 22 Hz (IRB 920 3HAC075721-001, IRB 1200 3HAC046983-001). 로봇+기초 기준이라 EFEM 프레임 1차 모드와 직접 비교는 안 됨."
F1_REFS = ["https://www.manualslib.com/manual/2606209/Abb-Irb-920.html?page=39",
           "https://www.manualslib.com/manual/2532790/Abb-Irb-1200.html?page=52"]


JUDGE_TEXT = {"ffu": ("FFU 장착부 변위", "d_ffu", "crit_ffu", "mm", ">"), "robot": ("로봇 장착부 변위", "d_robot", "crit_robot", "mm", ">"),
              "stress": ("최대 응력", "smax", "crit_stress", "MPa", ">"), "freq": ("1차 고유진동수", None, "crit_f1", "Hz", "<")}


def fails_text(a, crit):
    """failing criteria as short text, e.g. ['FFU 장착부 변위 2.23 > 1.0 mm', '1차 고유진동수 2.41 < 10 Hz']"""
    out = []
    for k, ok in judge(a, crit).items():
        if ok:
            continue
        lab, key, ck, unit, op = JUDGE_TEXT[k]
        v = _f1(a) if key is None else a[key]
        out.append(f"{lab} {v:.2f} {op} {crit.get(ck, MAT['allow'] if ck == 'crit_stress' else 0):g} {unit}")
    return out


def _score(a, crit):
    s = (max(0.0, a["d_ffu"] / crit["crit_ffu"] - 1) + max(0.0, a["d_robot"] / crit["crit_robot"] - 1)
         + max(0.0, a["smax"] / crit.get("crit_stress", MAT["allow"]) - 1))
    if crit.get("crit_f1", 0) > 0:
        s += max(0.0, crit["crit_f1"] / max(_f1(a), 1e-6) - 1)
    return s


def auto_reinforce(sz, loads, candidates, max_iter=8, progress=None, goal="weight"):
    """한 번에 하나씩 보강을 더한다.
    goal="weight": 무게 대비 개선이 가장 큰 보강부터, 기준을 만족하면 멈춤
    goal="disp"  : 변위가 가장 많이 줄어드는 보강부터, 최대 반복 횟수까지"""
    crit = sz["crit"]
    applied = []
    base = analyze(sz, loads, ())
    hist = [{"step": 0, "name": "초기 프레임", "a": base, "ok": all(judge(base, crit).values())}]
    cur = base
    for it in range(1, int(max_iter) + 1):
        if hist[-1]["ok"] and goal == "weight":
            break
        best = None
        for c in candidates:
            if c in applied:
                continue
            if progress:
                progress(f"{it}회차: {REINFORCE[c]} 검토 중")
            a = analyze(sz, loads, tuple(applied + [c]))
            gain = _score(cur, crit) - _score(a, crit)
            dkg = max(a["frame_kg"] - cur["frame_kg"], 0.05)
            if goal == "disp":
                key = (cur["d_ffu"] + cur["d_robot"] - a["d_ffu"] - a["d_robot"], -dkg)
            else:
                key = (gain > 1e-9, gain / dkg, -dkg)
            if best is None or key > best[0]:
                best = (key, c, a)
        if best is None:
            break
        _, c, a = best
        why = fails_text(cur, crit)
        applied.append(c); cur = a
        hist.append({"step": it, "name": REINFORCE[c], "a": a, "ok": all(judge(a, crit).values()), "why": why})
    return hist


# ===========================================================================
# 4) BOM, 내보내기
# ===========================================================================
def bom_rows(sz, applied=()):
    fr = build_frame(sz, {"ffu_kg": 0, "robot_kg": 0, "robot_force": 0, "lpm_kg": 0}, applied)
    p = sz["p"]
    cuts = {}
    # 절단 목록: 원래 직선(라인) 하나 = 프로파일 1본 (중심선 길이)
    for a, b, tag, sec in fr.lines:
        L = math.dist(a, b)
        key = (sec, round(L), tag)
        cuts[key] = cuts.get(key, 0) + 1
    rows = []
    for (sec, L, tag), n in sorted(cuts.items(), key=lambda kv: (kv[0][0], -kv[0][1])):
        rows.append(["프로파일", f"알루미늄 {sec.replace('x', '×')}", f"L{L}", n, "EA",
                     round(SECTIONS[sec]["A"] * L * MAT["rho"] * n, 2), tag])
    t = sz["panels"]
    W, D, H = sz["W"], sz["D"], sz["H"]
    for name, a_, b_, th, n in (("정면 패널", W, H, t["t_front"], 1), ("후면 패널", W, H, t["t_side"], 1),
                                ("측면 패널", D, H, t["t_side"], 2), ("상부 패널", W, D, t["t_top"], 1)):
        rows.append(["패널", f"{name} A5052 {th:g}t", f"{a_:.0f}×{b_:.0f}", n, "EA",
                     round(a_ * b_ * th * MAT["rho"] * n, 2), ""])
    rows.append(["고정 부품", FIXED["ffu"]["name"], "1175×650×363.5", 1, "EA", FIXED["ffu"]["mass"], "팀 하중 기준 70 kg"])
    rows.append(["구매품", "캐스터 (로봇 쪽 2개 포함)", "-", 6, "EA", "", ""])
    if fr.meta["feet"]:
        rows.append(["구매품", "레벨링 풋 (로봇 하부)", "-", len(fr.meta["feet"]), "EA",
                     round(FOOT_KG * len(fr.meta["feet"]), 2), "robot_foot"])
    joints = sum(1 for _ in fr.lines) * 2
    rows.append(["구매품", "코너 브래킷 (부재 끝마다, 추정)", "-", joints, "EA", "", ""])
    return rows


BOM_HEAD = ["구분", "품명", "규격/길이(mm)", "수량", "단위", "무게(kg)", "비고"]


def write_table(path, head, rows):
    """xlsx (openpyxl 있으면) 또는 CSV로 저장. 실제로 저장한 경로를 돌려준다."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.suffix == ".xlsx":
        try:
            import openpyxl
            wb = openpyxl.Workbook(); ws = wb.active
            ws.append(head)
            for r_ in rows:
                ws.append(r_)
            wb.save(path)
            return path
        except ImportError:
            path = path.with_suffix(".csv")
    with open(path, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f); w.writerow(head); w.writerows(rows)
    return path


def catia_params(sz, applied=()):
    r = sz["robot"]; t = sz["panels"]
    return [
        ("EFEM_W", round(sz["W"], 1), "mm"), ("EFEM_D", round(sz["D"], 1), "mm"), ("EFEM_H", round(sz["H"], 1), "mm"),
        ("Profile", ("40x40" if "upgrade" in applied else sz["profile"]), ""),
        ("Panel_Front_t", t["t_front"], "mm"), ("Panel_Side_t", t["t_side"], "mm"), ("Panel_Top_t", t["t_top"], "mm"),
        ("Frame_CX", round(sz.get("cx", 0.0), 1), "mm"), ("Robot_X", round(r["x"], 1), "mm"), ("Robot_Y", round(r["y"], 1), "mm"), ("Robot_Track", round(r["track"], 1), "mm"),
        ("Robot_Mount_Z", round(sz["mount_z"], 1), "mm"), ("Frame_Bottom_Z", round(sz["frame_bottom"], 1), "mm"),
        ("FFU_Mount_Z", round(sz["frame_top"], 1), "mm"),
        ("LPM1_X", round(sz["lpm_x"][0], 1), "mm"), ("LPM2_X", round(sz["lpm_x"][1], 1), "mm"),
        ("Brace", int("brace" in applied), ""), ("Robot_Grid", int("robot_grid" in applied), ""),
        ("FFU_Grid", int("ffu_grid" in applied), ""), ("Robot_Foot", int("robot_foot" in applied), ""),
    ]


def export_nfx(fr, folder, tag):
    """NFX에서 다시 만들 수 있도록 절점·요소·하중·지지 조건을 CSV로 저장."""
    folder = Path(folder); folder.mkdir(parents=True, exist_ok=True)
    out = []
    p = folder / f"{tag}_nodes.csv"
    with open(p, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f); w.writerow(["node", "x", "y", "z", "support", "Fx(N)", "Fy(N)", "Fz(N)"])
        for i, (x, y, z) in enumerate(fr.nodes):
            l = fr.loads.get(i, [0, 0, 0])
            w.writerow([i + 1, x, y, z, "pin" if i in fr.supports else "", round(l[0], 3), round(l[1], 3), round(l[2], 3)])
    out.append(p)
    p = folder / f"{tag}_elements.csv"
    with open(p, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f); w.writerow(["elem", "node_i", "node_j", "section", "A(mm2)", "I(mm4)", "J(mm4)", "group", "Iy(mm4)", "Iz(mm4)"])
        for k, (i, j, tag_, sec) in enumerate(fr.members):
            S = SECTIONS[sec]
            w.writerow([k + 1, i + 1, j + 1, sec, S["A"], S["I"], S["J"], tag_, S.get("Iy", S["I"]), S.get("Iz", S["I"])])
    out.append(p)
    return out




# ===========================================================================
# Configurator glue: frame size from this program's layout, JSON-friendly results
# ===========================================================================
import threading
TEAM_LOCK = threading.Lock()
LOADS_DEFAULT = {"ffu_kg": 70.0, "robot_kg": 70.0, "robot_force": 100.0, "lpm_kg": 0.0}
CRIT_DEFAULT = {"crit_ffu": 1.0, "crit_robot": 0.1, "crit_clear": 5.0, "crit_stress": 70.0, "crit_f1": 10.0}
PANELS_DEFAULT = {"t_front": 10.0, "t_side": 3.0, "t_top": 3.0}


def frame_from_layout(lay, profile="30x30", crit=None, panels=None):
    """sz dict for build_frame() from the configurator layout.
    Analysis box = team frame up to the FFU support level (z 1500 above the frame bottom); the part above the
    FFU (1500-1900, light cover frame) is left out, as in the teammate's model where the FFU sits on top."""
    fr, rb = lay["frame"], lay["robot"]["base"]
    p = float(profile.split("x")[0])
    W, D, H = fr["W"], fr["D"], fr["ffu_bar_z"]
    y_front = fr["y"] - D / 2                                   # outer front face (world y)
    return {
        "p": p, "profile": profile, "W": W, "D": D, "H": H, "cx": 0.0,
        "robot": {"x": rb[0] - fr["x"], "y": rb[1] - y_front - p / 2, "track": 0.0},
        "panels": dict(PANELS_DEFAULT, **(panels or {})),
        "crit": dict(CRIT_DEFAULT, **(crit or {})),
        "mount_z": fr["z"] + rb[2], "frame_bottom": fr["z"], "frame_top": fr["z"] + H,
        "lpm_x": list(fr["lpm_x"]),
        "_world": (fr["x"] - W / 2 + p / 2, y_front + p / 2, fr["z"] + p / 2),
    }


def _summ(a, crit):
    j = judge(a, crit)
    if "f" not in a:
        a["f"] = a["frame"].modal(a.get("self_weight", True))
    fr = a["frame"]
    return {"dmax": round(a["dmax"], 4), "f": [round(v, 2) for v in a["f"]],
            "ffu_node": fr.meta["ffu_node"] + 1, "robot_node": fr.meta["robot_node"] + 1,
            "d_ffu": round(a["d_ffu"], 4), "d_robot": round(a["d_robot"], 4), "smax": round(a["smax"], 2),
            "frame_kg": round(a["frame_kg"], 2), "total_kg": round(a["total_kg"], 2),
            "applied": list(a["applied"]), "judge": j, "ok": all(j.values())}


def model_json(a, sz, scale=None):
    """nodes / members / displacement / stress of one analysis for the 3D view (world mm)"""
    fr, res = a["frame"], a["res"]
    ox, oy, oz = sz["_world"]
    u = res["u"]
    dmax = max(res["disp"]) or 1.0
    return {"nodes": [[x + ox, y + oy, z + oz] for (x, y, z) in fr.nodes],
            "u": [[u[6 * i], u[6 * i + 1], u[6 * i + 2]] for i in range(len(fr.nodes))],
            "r": [[u[6 * i + 3], u[6 * i + 4], u[6 * i + 5]] for i in range(len(fr.nodes))],
            "members": [[i, j, tag, sec] for (i, j, tag, sec) in fr.members],
            "stress": [round(s, 2) for s in res["stress"]], "disp": [round(d, 4) for d in res["disp"]],
            "dmax": dmax, "smax": res["smax"], "supports": sorted(fr.supports),
            "ffu_node": fr.meta["ffu_node"], "robot_node": fr.meta["robot_node"], "allow": sz.get("crit", {}).get("crit_stress", MAT["allow"]),
            "forces": [[round(n, 1), round(my, 0), round(mz, 0)] for (n, my, mz) in res.get("forces", [])],
            "loads": {str(k): [round(v, 1) for v in f] for k, f in fr.loads.items()},
            "modes": fr.modal(a.get("self_weight", True), 3, shapes=True), "feet": list(fr.meta.get("feet", [])),
            "openings": [dict(o, box=[o["box"][0] + ox, o["box"][1] + oy, o["box"][2] + oz, o["box"][3] + ox, o["box"][4] + oy, o["box"][5] + oz])
                         for o in openings(sz)]}


def run(lay, opts):
    """opts: mode 'analyze' | 'reinforce', loads, crit, profile, candidates, max_iter, goal"""
    import time
    t0 = time.time()
    loads = dict(LOADS_DEFAULT, **{k: float(v) for k, v in (opts.get("loads") or {}).items() if k in LOADS_DEFAULT})
    loads["self_weight"] = bool(opts.get("self_weight", True))
    if opts.get("source") == "team":         # frame sized by the teammate's own rules (comparison)
        from . import team_frame_auto as T
        with TEAM_LOCK:
            T.use_parts(opts.get("parts", "saved"))
            inp = dict(T.DEFAULT_INPUTS, **(opts.get("team_inputs") or {}))
            inp.update({k: v for k, v in (opts.get("crit") or {}).items()})
            inp.update({k: v for k, v in (opts.get("panels") or {}).items()})
            inp["profile"] = opts.get("profile", inp.get("profile", "30x30"))
            sz = T.size_frame(inp)
        fr = lay["frame"]
        sz["_world"] = (fr["x"] - sz["W"] / 2 + sz["p"] / 2, fr["y"] - fr["D"] / 2 + sz["p"] / 2, fr["z"] + sz["p"] / 2)
    else:
        sz = frame_from_layout(lay, opts.get("profile", "30x30"), opts.get("crit"), opts.get("panels"))
    if opts.get("mode") == "reinforce":
        cands = [c for c in (opts.get("candidates") or DEFAULT_CANDIDATES) if c in REINFORCE]
        hist = auto_reinforce(sz, loads, cands, int(opts.get("max_iter", 8)), goal=opts.get("goal", "weight"))
    else:
        a = analyze(sz, loads, ())
        hist = [{"step": 0, "name": "초기 프레임", "a": a, "ok": all(judge(a, sz["crit"]).values())}]
    out = {"sz": {k: sz[k] for k in ("W", "D", "H", "profile", "crit", "panels", "robot", "lpm_x")}, "loads": loads,
           "source": opts.get("source", "config"),
           "history": [{"step": h["step"], "name": h["name"], "key": (h["a"]["applied"][-1] if h["step"] else ""),
                        "why": h.get("why", []), "fails": fails_text(h["a"], sz["crit"]), **_summ(h["a"], sz["crit"])} for h in hist],
           "before": model_json(hist[0]["a"], sz), "after": model_json(hist[-1]["a"], sz),
           "reinforce_names": REINFORCE, "elapsed_s": round(time.time() - t0, 2)}
    return out, sz, hist


def export(kind, lay, opts, out_dir, stamp):
    """bom | catia | nfx | report -> list of written files"""
    _, sz, hist = run(lay, opts)
    applied = tuple(hist[-1]["a"]["applied"])
    out_dir = Path(out_dir)
    if kind == "bom":
        return [write_table(out_dir / f"BOM_frame_{stamp}.xlsx", BOM_HEAD, bom_rows(sz, applied))]
    if kind == "catia":
        return [write_table(out_dir / f"CATIA_design_table_{stamp}.xlsx", [p[0] for p in catia_params(sz, applied)],
                            [[p[1] for p in catia_params(sz, applied)]])]
    if kind == "nfx":
        files = export_nfx(hist[0]["a"]["frame"], out_dir / f"NFX_{stamp}", "initial")
        files += case_info(hist[0]["a"], sz, out_dir / f"NFX_{stamp}", "initial")
        if len(hist) > 1:
            files += export_nfx(hist[-1]["a"]["frame"], out_dir / f"NFX_{stamp}", "reinforced")
            files += case_info(hist[-1]["a"], sz, out_dir / f"NFX_{stamp}", "reinforced")
        return files
    if kind == "report":
        rows = [[h["step"], h["name"], round(h["a"]["d_ffu"], 4), round(h["a"]["d_robot"], 4), round(h["a"]["smax"], 2),
                 round(_f1(h["a"]), 2), round(h["a"]["frame_kg"], 2), "만족" if h["ok"] else "초과"] for h in hist]
        c = sz["crit"]
        rows += [[""] * 8, ["판정 기준", "", "", "", "", "", "", ""],
                 ["FFU 변위", f"≤ {c['crit_ffu']:g} mm", "", "", "", "", "", ""],
                 ["로봇 변위", f"≤ {c['crit_robot']:g} mm", "", "", "", "", "", ""],
                 ["최대 응력", f"≤ {c.get('crit_stress', MAT['allow']):g} MPa", "", "", "", "", "", ""],
                 ["1차 고유진동수", f"≥ {c.get('crit_f1', 0):g} Hz", F1_SOURCE, "", "", "", "", ""]]
        rows += [["", "", u, "", "", "", "", ""] for u in F1_REFS]
        return [write_table(out_dir / f"analysis_report_{stamp}.xlsx",
                            ["단계", "보강", "FFU 변위(mm)", "로봇 변위(mm)", "최대 응력(MPa)", "1차 고유진동수(Hz)", "프레임 무게(kg)", "판정"], rows)]
    raise ValueError(kind)


def team_layout(inputs, parts="saved", action="size"):
    """teammate's layout sizing for the comparison section: frame size, station reach, margins, alarms + fixes,
    and (action='recommend') the recommended frame from their search"""
    from . import team_frame_auto as T
    import time
    t0 = time.time()
    with TEAM_LOCK:
        T.use_parts(parts)
        inp = dict(T.DEFAULT_INPUTS, **(inputs or {}))
        try:
            sz = T.size_frame(inp)
        except T.InputError as e:
            return {"error": str(e)}
        fx = T.fixes(sz)
        rec = T.recommend(inp) if action == "recommend" else None
        R = T.FIXED["robot"]
        out = {"sz": _jsafe(sz), "fixes": fx, "elapsed_s": round(time.time() - t0, 2),
               "fixed": {"robot": R["name"], "reach": R["link1"] + R["link2"] + R["paddle"] - R["tip_to_wafer"],
                         "swing_r": R["swing_r"], "lpm": T.FIXED["lpm"]["name"], "parts": parts,
                         "files": {k: v.get("name") for k, v in T.PART_FILES.items()} if parts != "builtin" else {}}}
        if rec:
            out["recommend"] = {"inputs": rec["inputs"], "W": rec["sz"]["W"], "D": rec["sz"]["D"], "H": rec["sz"]["H"],
                                "violation": rec["violation"], "feasible": rec["feasible"], "evaluated": rec["evaluated"]}
    return out


def team_meta():
    from . import team_frame_auto as T
    return {"defaults": T.DEFAULT_INPUTS, "labels": T.LABELS, "layouts": T.LAYOUT_TYPES,
            "aligner_sides": T.ALIGNER_SIDES, "frame_modes": T.FRAME_MODES}


def _jsafe(o):
    if isinstance(o, dict):
        return {str(k): _jsafe(v) for k, v in o.items()}
    if isinstance(o, (list, tuple)):
        return [_jsafe(v) for v in o]
    if isinstance(o, float):
        return round(o, 2)
    return o


# ===========================================================================
# NFX cross-check: case sheet for the NFX run + comparison of NFX results with this beam model
# ===========================================================================
METRICS = [("dmax", "최대 변위", "mm"), ("d_ffu", "FFU 장착부 변위", "mm"), ("d_robot", "로봇 장착부 변위", "mm"),
           ("smax", "최대 응력", "MPa"), ("f1", "1차 고유진동수", "Hz")]
# 12/15 team MIDAS NFX review (EFEM_Frame_MIDAS_Verification_Report.docx): reference only, different model
NFX_REFERENCE = {"name": "팀 MIDAS 모델 caster 6 원본 (1350×700×1885, 12/15)", "dmax": 0.276, "smax": 1.5, "f1": 2.72,
                 "note": "NFX 출력값. 응력은 PBAR 응력 회복점이 없어 축응력만. 같은 입력을 독립 재계산해 0.02 % 이내 일치 (검증 보고서). "
                         "이 프로그램의 빔 모델과는 형상·하중이 달라 대조 통계에는 넣지 않음."}


def bc_summary(sz, loads):
    return [("FFU", f"{loads['ffu_kg']:.0f} kg, 상부 4모서리 (점당 {loads['ffu_kg'] * 9.81 / 4:.1f} N)"),
            ("ATM 로봇", f"{loads['robot_kg']:.0f} kg (-Z) + 동작 하중 {loads['robot_force']:.0f} N (+X), 로봇 받침 절점"),
            ("LPM", f"{loads['lpm_kg']:.0f} kg / 대"),
            ("자중", "프레임 바 + 패널 무게 포함" if loads.get("self_weight", True) else "제외"),
            ("경계조건", "캐스터·레벨링 풋 절점 병진 3방향 구속 (회전 자유)"),
            ("재질·단면", f"E {MAT['E']:.0f} MPa, G {MAT['G']:.0f} MPa, 밀도 {MAT['rho'] * 1e6:.2f} g/cm3, 단면 {sz['profile']}"),
            ("응력 출력", "NFX PBAR 응력 회복점 C·D·E·F = (±15, ±15) 입력 (없으면 축응력만 나옴)")]


def case_info(a, sz, folder, tag):
    """case sheet (loads, BC, node numbers, this program's results) + an empty NFX result sheet to fill"""
    folder = Path(folder); folder.mkdir(parents=True, exist_ok=True)
    if "f" not in a:
        a["f"] = a["frame"].modal(a.get("self_weight", True))
    fr = a["frame"]
    loads = fr.meta.get("loads", {})
    p = folder / f"{tag}_case_info.csv"
    with open(p, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(["항목", "값"])
        sz2 = dict(sz, profile="40x40" if "upgrade" in fr.meta.get("applied", ()) else sz["profile"])
        for k, v in bc_summary(sz2, loads) if loads else []:
            w.writerow([k, v])
        w.writerow(["FFU 장착부 절점", fr.meta["ffu_node"] + 1]); w.writerow(["로봇 장착부 절점", fr.meta["robot_node"] + 1])
        w.writerow([]); w.writerow(["프로그램(빔 FEM) 결과", ""])
        vals = {"dmax": a["dmax"], "d_ffu": a["d_ffu"], "d_robot": a["d_robot"], "smax": a["smax"], "f1": (a["f"] or [0])[0]}
        for k, lab, u in METRICS:
            w.writerow([f"{lab} ({u})", round(vals[k], 4)])
    q = folder / f"{tag}_NFX_result_fill.csv"
    with open(q, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f); w.writerow(["item", "value", "설명"])
        for k, lab, u in METRICS:
            w.writerow([k, "", f"{lab} [{u}] NFX 결과를 적어 프로그램 구조해석 탭 'NFX 대조'에서 불러오기"])
    return [p, q]


def parse_nfx_csv(text, ffu_node=None, robot_node=None):
    """NFX result -> {dmax, d_ffu, d_robot, smax, f1}. Reads (a) the item,value sheet above, or (b) result tables
    exported from NFX: a node column + translation columns (T1/T2/T3, TX.., or Total), stress columns, frequency column."""
    import io, re
    rows = [r for r in csv.reader(io.StringIO(text.replace("\t", ","))) if any(c.strip() for c in r)]
    out = {}
    keys = {k for k, _, _ in METRICS}
    for r in rows:                                      # (a) item,value
        if len(r) >= 2 and r[0].strip() in keys:
            try:
                out[r[0].strip()] = float(r[1])
            except ValueError:
                pass
    if out:
        return out
    # (b) table: find the header row
    num = lambda s: re.fullmatch(r"\s*[-+]?\d*\.?\d+(e[-+]?\d+)?\s*", s, re.I) is not None
    for hi, h in enumerate(rows):
        if sum(1 for c in h if c.strip() and not num(c)) >= 2 and hi + 1 < len(rows) and sum(num(c) for c in rows[hi + 1]) >= 2:
            break
    else:
        return out
    H = [c.strip().lower() for c in rows[hi]]
    data = [r for r in rows[hi + 1:] if sum(num(c) for c in r) >= 2]
    col = lambda pats: [i for i, c in enumerate(H) if any(re.search(p, c) for p in pats)]
    f = lambda r, i: float(r[i]) if i < len(r) and num(r[i]) else 0.0
    nodec = col([r"^node", r"절점", r"^id$"])
    tot = col([r"total", r"magnitude", r"합성", r"^t$"])
    tr = [col([p])[0] for p in (r"^(t1|tx|dx|ux|x)\b", r"^(t2|ty|dy|uy|y)\b", r"^(t3|tz|dz|uz|z)\b") if col([p])]
    st = col([r"stress", r"응력", r"von", r"mpa", r"n/mm"])
    fq = col([r"freq", r"진동수", r"hz"])
    if fq:
        fs = sorted(v for v in (f(r, fq[0]) for r in data) if v > 0)
        if fs:
            out["f1"] = fs[0]
    if st:
        out["smax"] = max(abs(f(r, i)) for r in data for i in st)
    if tot or len(tr) == 3:
        def mag(r):
            return abs(f(r, tot[0])) if tot else math.sqrt(sum(f(r, i) ** 2 for i in tr))
        out["dmax"] = max(mag(r) for r in data)
        if nodec:
            byn = {int(f(r, nodec[0])): r for r in data}
            if ffu_node in byn:
                r = byn[ffu_node]
                out["d_ffu"] = abs(f(r, tr[2])) if len(tr) == 3 else mag(r)
            if robot_node in byn:
                out["d_robot"] = mag(byn[robot_node])
    return out


def compare_stats(rows):
    """per metric over saved cases: n, MAE, MAPE %, R^2 (NFX = reference)"""
    st = {}
    for k, lab, u in METRICS:
        pr = [(float(r[f"prog_{k}"]), float(r[f"nfx_{k}"])) for r in rows
              if r.get(f"nfx_{k}") not in (None, "") and r.get(f"prog_{k}") not in (None, "")]
        if not pr:
            continue
        n = len(pr)
        mae = sum(abs(p - q) for p, q in pr) / n
        mape = sum(abs(p - q) / abs(q) for p, q in pr if q) / max(1, sum(1 for _, q in pr if q)) * 100
        mq = sum(q for _, q in pr) / n
        sst = sum((q - mq) ** 2 for _, q in pr)
        r2 = 1 - sum((q - p) ** 2 for p, q in pr) / sst if n >= 2 and sst > 0 else None
        st[k] = {"label": lab, "unit": u, "n": n, "mae": mae, "mape": mape, "r2": r2, "pairs": pr}
    return st
