"""Teammate's program EFEM_Frame_Auto.py (TriFab team 3) - engine part, used here as the
"팀원 배치 산출 (비교)" section of the frame tab. Copied unchanged: sections 1) fixed parts, 2) layout -> motion
check -> frame size, 3) 3D frame analysis, 4) BOM / CATIA / NFX, 2-1) alarm fixes + recommended frame size.
Only the tkinter screen and the mesh renderer are left out. The teammate's saved part settings
(parts/parts_config.json from the zip) are applied at import, as the original program does at start-up.
"""
from __future__ import annotations

from pathlib import Path
import base64
import copy as _copy
import csv
import datetime as _dt
import json
import math
import os
import struct
import subprocess
import sys
import threading
import traceback
import zlib

# ===========================================================================
# 1) 고정 부품 (첨부 STEP에서 측정한 값)
# ===========================================================================
# ATM 로봇: ATM_Robot_v10_folded.step / _extended.step + ATM_Robot_Handoff.md
# LPM     : LP-00-000_LoadPort_RV201F07N_base_r83.stp
# FFU     : EP01-FFU-000_FFU_1175x650.step
# 단위 mm, kg. "가정"이라고 적힌 값은 측정이 아니라 임시값이므로 확인 후 바꿔 쓸 것.
FIXED = {
    "robot": {
        "name": "ATM Robot v10 (SCARA 2링크 + 트윈 핸드)",
        "flange_d": 392.0,          # 장착 플랜지 지름 (STEP bbox x -196~196)
        "folded_size": (496.0, 425.0, 823.5),  # 접은 자세 bbox (Z0)
        "swing_r": 300.0,           # 접은 자세 회전 반경 (STEP 메시 최대 반경)
        "base_z": -6.0,             # 로봇 원점 기준 바닥판 아랫면
        "top_z_z300": 1117.5,       # Z300일 때 최고점 (extended STEP)
        "hand_z0": 797.0,           # Z0일 때 패들 높이 (최대 반경 지점의 z)
        "z_stroke": 300.0,          # 문서: Z 스트로크 300
        "link1": 180.0, "link2": 180.0,   # 문서: 축간 180 / 180
        "paddle": 300.0,            # 문서: 손목축 ~ 패들 끝 300
        "tip_to_wafer": 150.0,      # 가정: 패들 끝 -> 웨이퍼 중심 (300 mm 웨이퍼 반지름)
        "mass": 40.0,               # 가정: 로봇 무게 (문서에 없음)
    },
    "lpm": {
        "name": "Load Port RV201F07N",
        "size": (502.7, 564.7, 1388.8),   # STEP bbox
        "plate_w": 500.0,           # 장착판 (Base_Plate_Frame) 폭
        "protrude_in": 43.3,        # 장착면에서 EFEM 안쪽으로 튀어나온 길이
        "top_z": 1387.3,            # 지면 기준 최고점
        "pin_top_z": 917.5,         # 키네마틱 핀 윗면 (SEMI E57)
        "wafer_center_depth": 250.0,  # 가정: 장착면 -> FOUP 웨이퍼 중심 (핀 배치 중심으로 추정)
        "slot1_above_pin": 25.0,    # 가정: 핀 윗면 -> 1번 슬롯
        "slot_pitch": 10.0, "slots": 25,
    },
    "ffu": {
        "name": "FFU EP01-FFU-000 (1175×650)",
        "size": (1175.0, 650.0, 363.5),   # STEP bbox
        "below_mount": 58.3,        # 장착면(z=0) 아래로 내려오는 나이프 엣지
        "above_mount": 305.2,       # 장착면 위 높이
        "mass": 30.0,               # 가정: STEP에 무게 정보 없음
    },
    "aligner": {
        "name": "웨이퍼 얼라이너 (임시값)",
        "size": (300.0, 300.0, 250.0),  # 가정: 파일을 넣으면 측정값으로 바뀜
        "wafer_z": 1000.0,          # 가정: 얼라이너 웨이퍼 높이 (지면 기준)
        "wafer_above_base": 230.0,  # 가정: 얼라이너 바닥 -> 웨이퍼 높이
        "mass": 15.0,               # 가정
    },
    "ll": {
        "name": "로드락 (임시값)",
        "width": 400.0,             # 가정
        "depth": 380.0,             # 가정: 그림용 깊이
        "wafer_above_base": 160.0,  # 가정: 그림용 (로드락 바닥 -> 웨이퍼)
        "wafer_center_depth": 250.0,  # 가정: 후면 벽 -> 로드락 웨이퍼 중심
        "wafer_z": 1050.0,          # 가정: 로드락 웨이퍼 높이 (지면 기준)
        "x_offset": None,           # None = LPM 중심과 같은 x
    },
    "current_design": (1380.0, 700.0, 1820.0),   # 팀 현재 EFEM 프레임 W×D×H
}

LAYOUT_TYPES = ["로봇 중앙 고정", "로봇 주행축", "LPM 오프셋"]
ALIGNER_SIDES = ["자동 (빈 공간)", "없음", "왼쪽 벽", "오른쪽 벽"]
FRAME_MODES = ["자동 산출", "내 설계 검증"]
ARM_HALF_W = 35.0      # 가정: 로봇 링크 폭의 절반 (팔꿈치가 벽에 닿는지 볼 때 사용)

DEFAULT_INPUTS = {
    "layout": "로봇 중앙 고정",
    "robot_x": 0.0,          # EFEM 중심 기준 로봇 X
    "robot_y": "",           # 빈칸 = 자동 (전면 돌출부 + 여유 + 회전 반경)
    "lpm_pitch": 505.0,      # LPM 중심 간격
    "lpm_offset": 150.0,     # LPM 오프셋 배치일 때 LPM 묶음 이동량
    "track_len": "",         # 주행축 길이, 빈칸 = 자동 (LPM 간격)
    "clear_front": 20.0,     # 로봇 회전 영역 ~ LPM 돌출부
    "clear_wall": 50.0,      # 로봇 회전 영역 ~ 측면/후면 벽
    "side_margin": 40.0,     # LPM 바깥 ~ 프레임 끝
    "frame_bottom": 100.0,   # 지면 ~ 프레임 하단 (캐스터·레벨러)
    "top_clear": 100.0,      # 로봇 최고점 ~ FFU 아래 끝
    "profile": "30x30",
    "t_front": 10.0, "t_side": 3.0, "t_top": 3.0,
    "crit_ffu": 1.0, "crit_robot": 0.1, "crit_clear": 5.0,
    "reach_override": "",    # 검토용 웨이퍼 도달 거리 (빈칸 = 로봇 고정값 510)
    "aligner_side": "자동 (빈 공간)",  # 웨이퍼 얼라이너 위치
    "aligner_y": "",         # 얼라이너 중심 Y, 빈칸 = 자동
    "ll_x_a": "",            # 로드락 A 중심 X (EFEM 중심 기준), 빈칸 = LPM1과 같게
    "ll_x_b": "",            # 로드락 B 중심 X, 빈칸 = LPM2와 같게
    "frame_mode": "자동 산출",  # 자동 산출 / 내 설계 검증
    "user_W": "1380", "user_D": "700", "user_H": "1820", "user_cx": "",   # 내 설계 프레임 (바깥 치수)
}

# 로봇 속도 (사이클 시간 계산용, 가정)
SPEED = {"rot_deg_s": 180.0, "track_mm_s": 800.0, "pick_s": 1.2, "place_s": 1.2}

# 알루미늄 프로파일 단면 (카탈로그 근사값 - 사용하는 제품 값으로 교체할 것)
SECTIONS = {
    "30x30": {"A": 330.0, "I": 27000.0, "J": 8000.0, "c": 15.0},
    "40x40": {"A": 560.0, "I": 90000.0, "J": 25000.0, "c": 20.0},
}
MAT = {"E": 69000.0, "G": 26000.0, "rho": 2.7e-6, "g": 9.81, "allow": 70.0}  # N, mm, MPa, kg/mm3


class InputError(Exception):
    pass


def _num(inp, key, lo=None, hi=None, allow_blank=False):
    raw = inp.get(key, "")
    if allow_blank and (raw is None or str(raw).strip() == ""):
        return None
    try:
        v = float(str(raw).strip())
    except (TypeError, ValueError):
        raise InputError(f"'{LABELS.get(key, key)}' 값이 숫자가 아닙니다: {raw}")
    if (lo is not None and v < lo) or (hi is not None and v > hi):
        raise InputError(f"'{LABELS.get(key, key)}' 값은 {lo:g} ~ {hi:g} 범위여야 합니다 (입력 {v:g})")
    return v


LABELS = {
    "robot_x": "로봇 중심 X", "robot_y": "로봇 중심 Y", "lpm_pitch": "LPM 간격",
    "lpm_offset": "LPM 오프셋", "track_len": "주행축 길이", "clear_front": "로봇–LPM 여유",
    "clear_wall": "로봇–벽 여유", "side_margin": "LPM 바깥 여유", "frame_bottom": "프레임 하단 높이",
    "top_clear": "로봇 상부 여유", "t_front": "정면 패널", "t_side": "측면·후면 패널",
    "t_top": "상부 패널", "crit_ffu": "FFU 변위 기준", "crit_robot": "로봇 변위 기준",
    "crit_clear": "최소 여유 간격", "ffu_kg": "FFU 무게", "robot_kg": "ATM 로봇 무게",
    "robot_force": "로봇 동작 하중", "lpm_kg": "LPM 하중", "max_iter": "최대 반복 횟수",
    "reach_override": "검토용 도달 거리",
}


# ===========================================================================
# 2) 배치 -> 동작 검사 -> 프레임 치수
# ===========================================================================
def size_frame(inp):
    """배치 입력으로 로봇 동작을 검사하고 EFEM 프레임 치수를 산출한다."""
    R, L, LL = FIXED["robot"], FIXED["lpm"], FIXED["ll"]
    layout = inp.get("layout", LAYOUT_TYPES[0])
    if layout not in LAYOUT_TYPES:
        raise InputError(f"알 수 없는 배치 유형: {layout}")
    p_name = inp.get("profile", "30x30")
    if p_name not in SECTIONS:
        raise InputError(f"알 수 없는 프로파일: {p_name}")
    p = float(p_name.split("x")[0])
    rx = _num(inp, "robot_x", -1000, 1000)
    ry_in = _num(inp, "robot_y", 0, 3000, allow_blank=True)
    pitch = _num(inp, "lpm_pitch", L["size"][0], 2000)
    off = _num(inp, "lpm_offset", -1000, 1000)
    track_in = _num(inp, "track_len", 0, 5000, allow_blank=True)
    cf = _num(inp, "clear_front", 0, 500)
    cw = _num(inp, "clear_wall", 0, 500)
    sm = _num(inp, "side_margin", 0, 500)
    fb = _num(inp, "frame_bottom", 0, 500)
    tc = _num(inp, "top_clear", 0, 1000)
    F = FIXED["ffu"]
    for k in ("t_front", "t_side", "t_top"):
        _num(inp, k, 0.5, 30)
    crit_clear = _num(inp, "crit_clear", 0, 500)
    reach_ov = _num(inp, "reach_override", 100, 3000, allow_blank=True)
    _num(inp, "crit_ffu", 0.001, 100)
    _num(inp, "crit_robot", 0.001, 100)
    al_side = inp.get("aligner_side", "없음") or "없음"
    if al_side not in ALIGNER_SIDES:
        raise InputError(f"알 수 없는 얼라이너 위치: {al_side}")
    al_y_in = _num(inp, "aligner_y", 0, 3000, allow_blank=True)
    A = FIXED["aligner"]
    ll_in = [_num(inp, "ll_x_a", -3000, 3000, allow_blank=True), _num(inp, "ll_x_b", -3000, 3000, allow_blank=True)]
    mode = inp.get("frame_mode", "자동 산출") or "자동 산출"
    verify = mode == "내 설계 검증"
    if verify:
        uW = _num(inp, "user_W", 300, 6000); uD = _num(inp, "user_D", 200, 4000); uH = _num(inp, "user_H", 300, 4000)
        ucx = _num(inp, "user_cx", -3000, 3000, allow_blank=True) or 0.0
    t_back = float(inp.get("t_side", 3) or 3)

    r = R["swing_r"]
    wst = R["paddle"] - R["tip_to_wafer"]           # 손목축 -> 웨이퍼 중심
    L1, L2 = R["link1"], R["link2"]
    reach = L1 + L2 + wst
    if reach_ov is not None:                         # 검토용: 링크 길이를 같은 비율로 늘려 본다
        k_ = max(reach_ov - wst, 1.0) / (L1 + L2)
        L1, L2, reach = L1 * k_, L2 * k_, reach_ov
    n_lpm = 2
    group_x = off if layout == "LPM 오프셋" else 0.0
    lpm_x = [group_x + (i - (n_lpm - 1) / 2) * pitch for i in range(n_lpm)]
    ll_x = list(lpm_x) if LL["x_offset"] is None else [-LL["x_offset"], LL["x_offset"]]
    if layout == "LPM 오프셋":
        ll_x = [x - group_x for x in ll_x]   # 로드락은 고정 위치(중앙 기준)
    ll_x = [ll_x[i] if ll_in[i] is None else ll_in[i] for i in range(2)]   # 로드락은 LPM과 따로 둘 수 있음

    # 로봇 위치 (y: 전면 장착면 기준 안쪽 방향 +)
    y_auto = L["protrude_in"] + cf + r
    ry = y_auto if ry_in is None else ry_in
    if layout == "로봇 주행축":
        span = max(lpm_x + ll_x) - min(lpm_x + ll_x)
        track = span if track_in is None else track_in
    else:
        track = 0.0

    # 내부 공간 (프레임 안쪽, 프로파일 안쪽 면 기준)
    back_wall = ry + r + cw
    env_left, env_right = rx - track / 2 - r, rx + track / 2 + r
    half_need_robot = max(abs(env_left), abs(env_right)) + cw
    aw, ad = A["size"][0], A["size"][1]
    ag = max(crit_clear, 10.0)          # 얼라이너 ↔ 벽 간격 (고정물이라 판정 기준 간격만)

    def side_aligner(side):
        ax = env_right + cw + aw / 2 if side == "오른쪽 벽" else env_left - cw - aw / 2
        ay = ry if al_y_in is None else al_y_in
        return {"x": ax, "y": ay, "w": aw, "d": ad, "side": side, "y_auto": al_y_in is None,
                "base_z": A["wafer_z"] - A["wafer_above_base"]}

    aligner = side_aligner(al_side) if al_side in ("왼쪽 벽", "오른쪽 벽") else None
    half_need_al = 0.0
    if aligner:
        back_wall = max(back_wall, aligner["y"] + ad / 2 + ag)
    inner_D = back_wall
    lpm_left = min(lpm_x) - L["size"][0] / 2
    lpm_right = max(lpm_x) + L["size"][0] / 2
    # 프레임 안쪽 좌우 경계: 로봇 회전 영역, LPM(바깥 폭 기준), 얼라이너 중 가장 바깥
    lefts = [env_left - cw, lpm_left - sm + p]
    rights = [env_right + cw, lpm_right + sm - p]
    if aligner:
        lefts.append(aligner["x"] - aligner["w"] / 2 - ag)
        rights.append(aligner["x"] + aligner["w"] / 2 + ag)
    lb, rb = min(lefts), max(rights)
    ffu_inner = F["size"][0] - 2 * p                 # FFU 테두리가 프레임 윗면에 얹힘
    if rb - lb < ffu_inner:
        mid = (lb + rb) / 2
        lb, rb = mid - ffu_inner / 2, mid + ffu_inner / 2
    cx = (lb + rb) / 2                               # 프레임 중심 X (얼라이너가 한쪽에 있으면 0이 아님)
    inner_half = (rb - lb) / 2
    del half_need_robot, half_need_al
    W = 2 * inner_half + 2 * p
    inner_D = max(inner_D, F["size"][1] - 2 * p)
    D = inner_D + 2 * p
    back_wall = inner_D
    fits = []     # 내 설계 검증: (항목, 여유 mm) - 0 미만이면 들어가지 않음

    def robot_clear(x, y, hw, hd):
        """사각형(중심 x,y, 반폭 hw, 반깊이 hd)과 로봇 회전 영역(주행축 포함) 사이 거리"""
        qx = min(max(x, rx - track / 2), rx + track / 2)
        dx_ = max(abs(x - qx) - hw, 0.0); dy_ = max(abs(y - ry) - hd, 0.0)
        return math.hypot(dx_, dy_) - r

    def place_aligner(lb_, rb_, bw_):
        """프레임 안 빈 공간에서 얼라이너 자리를 찾는다 (로봇 회전 영역·벽·LPM 돌출부 피함, 로드락에 가까운 곳 우선)"""
        best = None
        y0 = L["protrude_in"] + cf + ad / 2
        nx, ny = 24, 16
        for i in range(nx + 1):
            x = lb_ + ag + aw / 2 + (rb_ - lb_ - 2 * ag - aw) * i / nx
            for j in range(ny + 1):
                y = y0 + (bw_ - ag - ad / 2 - y0) * j / ny
                if rb_ - lb_ - 2 * ag < aw or bw_ - ag - ad / 2 < y0:
                    continue
                if robot_clear(x, y, aw / 2, ad / 2) < cw - 1e-6:
                    continue
                bx_ = min(max(x, rx - track / 2), rx + track / 2) if track > 0 else rx
                if math.hypot(x - bx_, y - ry) - wst > L1 + L2 + 1e-6:
                    continue
                cost = min(math.hypot(x - lx, y - bw_) for lx in ll_x)
                if best is None or cost < best[0]:
                    best = (cost, x, y)
        return best

    if al_side == "자동 (빈 공간)":
        lb0, rb0, bw0 = cx - inner_half, cx + inner_half, back_wall
        if verify:
            lb0, rb0, bw0 = ucx - uW / 2 + p, ucx + uW / 2 - p, uD - 2 * p
        found = place_aligner(lb0, rb0, bw0)
        if found:
            aligner = {"x": found[1], "y": found[2], "w": aw, "d": ad, "side": "자동 (빈 공간)", "y_auto": True,
                       "base_z": A["wafer_z"] - A["wafer_above_base"]}
        elif not verify:
            # 빈 곳이 없으면 프레임이 덜 커지는 쪽 벽에 붙인다
            cands = []
            for side in ("오른쪽 벽", "왼쪽 벽"):
                a_ = side_aligner(side)
                lb_, rb_ = min(lb, a_["x"] - aw / 2 - ag), max(rb, a_["x"] + aw / 2 + ag)
                cands.append((rb_ - lb_, a_, lb_, rb_))
            _, aligner, lb, rb = min(cands, key=lambda t: t[0])
            aligner["side"] = "자동 → " + aligner["side"]
            cx, inner_half = (lb + rb) / 2, (rb - lb) / 2
            W = 2 * inner_half + 2 * p
            back_wall = max(back_wall, aligner["y"] + ad / 2 + ag); inner_D = back_wall; D = inner_D + 2 * p
        else:
            fits.append(("얼라이너 놓을 빈 공간", -1.0))

    if verify:     # 내 설계 프레임 크기로 바꿔서 들어가는지·닿는지 검사
        W, D, cx = uW, uD, ucx
        inner_half = W / 2 - p
        inner_D = D - 2 * p
        back_wall = inner_D
        fits.append(("LPM 좌측 끝 ↔ 프레임 바깥", (lpm_left - (cx - W / 2))))
        fits.append(("LPM 우측 끝 ↔ 프레임 바깥", ((cx + W / 2) - lpm_right)))
        fits.append(("FFU 폭 ↔ 프레임 폭", W - F["size"][0]))
        fits.append(("FFU 깊이 ↔ 프레임 깊이", D - F["size"][1]))

    # 높이: 로봇은 하단 프로파일 위에 장착
    mount_z = fb + p
    robot_origin_z = mount_z - R["base_z"]
    robot_top = robot_origin_z + R["top_z_z300"]
    frame_top = max(robot_top + tc + F["below_mount"], L["top_z"])   # = FFU 장착면
    if verify:
        frame_top = fb + uH
        fits.append(("로봇 최고점 ↔ FFU 아래 끝", frame_top - F["below_mount"] - robot_top))
        fits.append(("LPM 최고점 ↔ 프레임 윗면", frame_top - L["top_z"]))
    H = frame_top - fb
    total_top = frame_top + F["above_mount"]

    # 웨이퍼 높이 검사
    hand_lo = robot_origin_z + R["hand_z0"]
    hand_hi = hand_lo + R["z_stroke"]
    foup_lo = L["pin_top_z"] + L["slot1_above_pin"]
    foup_hi = foup_lo + (L["slots"] - 1) * L["slot_pitch"]
    z_ok_lpm = hand_lo <= foup_lo and hand_hi >= foup_hi
    z_ok_ll = hand_lo <= LL["wafer_z"] <= hand_hi
    z_ok_al = aligner is None or hand_lo <= A["wafer_z"] <= hand_hi

    # 스테이션 웨이퍼 중심 (EFEM 좌표, y=0 전면 장착면)
    stations = {}
    for i, x in enumerate(lpm_x):
        stations[f"LPM{i + 1}"] = (x, -L["wafer_center_depth"], "LPM")
    for i, x in enumerate(ll_x):
        stations["LL-" + "AB"[i]] = (x, back_wall + p + t_back + LL["wafer_center_depth"], "LL")
    if aligner:
        stations["AL"] = (aligner["x"], aligner["y"], "AL")

    def robot_x_for(sx):
        if track > 0:
            return min(max(sx, rx - track / 2), rx + track / 2)
        return rx

    xl, xr_ = cx - inner_half, cx + inner_half      # 프레임 안쪽 면
    y_front_in = L["protrude_in"]                    # LPM 도어 오프너 돌출 끝
    qmin, qmax = abs(L1 - L2), L1 + L2

    def arm_pose(bx, wx, wy):
        """손목 위치(wx, wy)에 대한 팔꿈치 2가지 중 벽에서 더 먼 쪽. 반환: (팔꿈치, 벽 여유) 또는 None"""
        dx_, dy_ = wx - bx, wy - ry
        q = math.hypot(dx_, dy_)
        if q > qmax + 1e-6 or q < qmin - 1e-6 or q < 1e-9:
            return None
        ca = max(-1.0, min(1.0, (L1 * L1 + q * q - L2 * L2) / (2 * L1 * q)))
        a0, da = math.atan2(dy_, dx_), math.acos(ca)
        best = None
        for sgn in (1, -1):
            ex, ey = bx + L1 * math.cos(a0 + sgn * da), ry + L1 * math.sin(a0 + sgn * da)
            clr = min(ex - xl, xr_ - ex, ey - y_front_in, back_wall - ey) - ARM_HALF_W
            if best is None or clr > best[1]:
                best = ((ex, ey), clr)
        return best

    st_res = {}
    for name, (sx, sy, kind) in stations.items():
        bx = robot_x_for(sx)
        dx, dy = sx - bx, sy - ry
        need = math.hypot(dx, dy)
        ang = math.degrees(math.atan2(dx, dy)) % 360   # 0° = 후면(+y), 시계 방향
        # 진입 방향: LPM은 -y로 곧게, 로드락은 +y로 곧게 넣고 빼야 함. 얼라이너는 로봇 쪽에서 바로.
        if kind == "LPM":
            ux, uy, entry = 0.0, -1.0, "−Y 직선"
            y_in = y_front_in + 150 + 10              # 웨이퍼가 FOUP에서 다 빠진 위치
        elif kind == "LL":
            ux, uy, entry = 0.0, 1.0, "+Y 직선"
            y_in = back_wall - 150 - 10
        else:
            ux, uy = (dx / need, dy / need) if need > 1e-9 else (0.0, 1.0)
            entry, y_in = "방사", sy
        wx, wy = sx - ux * wst, sy - uy * wst          # 손목축 위치 (웨이퍼 중심에서 패들 방향 반대로)
        q = math.hypot(wx - bx, wy - ry)
        pose = arm_pose(bx, wx, wy)
        # 넣고 빼는 직선 구간에서 팔꿈치가 벽에 닿는지 (몇 점 샘플)
        min_clr, path_ok = (pose[1] if pose else -999.0), pose is not None
        if pose and kind in ("LPM", "LL"):
            for t in (0.0, 0.25, 0.5, 0.75):
                yy = sy + (y_in - sy) * t
                pp = arm_pose(bx, sx - ux * wst, yy - uy * wst)
                if pp is None:
                    path_ok = False; break
                min_clr = min(min_clr, pp[1])
        arm = None
        if pose:
            arm = [(bx, ry), pose[0], (wx, wy), (sx, sy)]
        ok_reach = pose is not None and path_ok
        st_res[name] = {"x": sx, "y": sy, "robot_x": bx, "reach": q + wst, "q": q, "qmax": qmax, "angle": ang,
                        "entry": entry, "elbow_clear": min_clr, "arm": arm,
                        "ok": ok_reach and min_clr >= -1e-6, "reach_ok": ok_reach, "kind": kind}

    if aligner:   # 실제 흐름: LPM -> 얼라이너 -> 로드락, 로드락 -> LPM
        paths = [("LPM1", "AL"), ("LPM2", "AL"), ("AL", "LL-A"), ("LL-B", "LPM1"), ("LL-B", "LPM2")]
    else:
        paths = [("LPM1", "LL-A"), ("LPM2", "LL-A"), ("LL-B", "LPM1"), ("LL-B", "LPM2")]
    path_res = []
    for a, b in paths:
        sa, sb = st_res[a], st_res[b]
        d = abs(sa["angle"] - sb["angle"]) % 360
        rot = min(d, 360 - d)
        travel = abs(sa["robot_x"] - sb["robot_x"])
        t = (SPEED["pick_s"] + SPEED["place_s"] + rot / SPEED["rot_deg_s"]
             + travel / SPEED["track_mm_s"])
        z_ok = ((z_ok_lpm if "LPM" in a or "LPM" in b else True) and (z_ok_ll if "LL" in a or "LL" in b else True)
                and (z_ok_al if "AL" in (a, b) else True))
        ok = sa["ok"] and sb["ok"] and z_ok
        path_res.append({"path": f"{a} → {b}", "rot": rot, "reach": max(sa["reach"], sb["reach"]),
                         "time": t, "ok": ok, "z_ok": z_ok,
                         "why": "" if ok else ("도달 거리 부족" if not (sa["ok"] and sb["ok"]) else "Z 높이 범위 밖")})
    cycle = (sum(p_["time"] for p_ in path_res) / len(path_res)) * 2  # 웨이퍼 1장 왕복

    margins = {
        "전면(LPM 돌출부)": ry - r - L["protrude_in"],
        "후면": back_wall - ry - r,
        "좌측": env_left - (cx - inner_half),
        "우측": (cx + inner_half) - env_right,
    }
    if aligner:
        margins["얼라이너 전면"] = aligner["y"] - aligner["d"] / 2 - L["protrude_in"]
        margins["로봇 ↔ 얼라이너"] = robot_clear(aligner["x"], aligner["y"], aligner["w"] / 2, aligner["d"] / 2)
        margins["얼라이너 ↔ 벽"] = min(aligner["x"] - aligner["w"] / 2 - (cx - inner_half),
                                     (cx + inner_half) - aligner["x"] - aligner["w"] / 2,
                                     back_wall - aligner["y"] - aligner["d"] / 2)
    min_margin = min(margins.values())
    interference = min_margin < 0
    reach_ok = sum(1 for s in st_res.values() if s["ok"])
    fit_ok = all(v_ >= -1e-6 for _, v_ in fits)
    ok = (not interference) and fit_ok and min_margin >= crit_clear - 1e-6 and reach_ok == len(st_res) and z_ok_lpm and z_ok_ll and z_ok_al

    issues = []
    if interference:
        k = min(margins, key=margins.get)
        issues.append(("E-INT", f"간섭: 로봇 회전 영역이 {k} 쪽과 {-margins[k]:.1f} mm 겹침"))
    elif min_margin < crit_clear - 1e-6:
        issues.append(("W-CLR", f"여유 간격 부족: 최소 {min_margin:.1f} mm < 기준 {crit_clear:g} mm"))
    for n, s in st_res.items():
        if not s["reach_ok"]:
            issues.append(("E-REACH", f"{n} 도달 불가 ({s['entry']} 진입): 손목까지 {s['q']:.0f} mm 필요 > 팔 길이 {s['qmax']:.0f} mm"))
        elif s["elbow_clear"] < -1e-6:
            issues.append(("E-ARM", f"{n}: 넣고 빼는 동안 팔꿈치가 벽·LPM 돌출부에 닿음 (여유 {s['elbow_clear']:.0f} mm)"))
    for k_, v_ in fits:
        if v_ < -1e-6:
            issues.append(("E-FIT", f"내 설계 프레임에 안 맞음: {k_} {v_:.0f} mm"))
    if not z_ok_lpm:
        issues.append(("E-Z", f"FOUP 높이 도달 불가: 핸드 {hand_lo:.0f}~{hand_hi:.0f} mm, FOUP {foup_lo:.0f}~{foup_hi:.0f} mm"))
    if not z_ok_ll:
        issues.append(("E-Z", f"로드락 높이 도달 불가: 핸드 {hand_lo:.0f}~{hand_hi:.0f} mm, 로드락 {LL['wafer_z']:.0f} mm"))
    if not z_ok_al:
        issues.append(("E-Z", f"얼라이너 높이 도달 불가: 핸드 {hand_lo:.0f}~{hand_hi:.0f} mm, 얼라이너 {A['wafer_z']:.0f} mm"))

    return {
        "inputs": dict(inp), "layout": layout, "profile": p_name, "p": p,
        "W": W, "D": D, "H": H, "inner_half": inner_half, "inner_D": inner_D, "cx": cx,
        "frame_bottom": fb, "frame_top": frame_top, "mount_z": mount_z, "total_top": total_top,
        "robot": {"x": rx, "y": ry, "y_auto": ry_in is None, "r": r, "reach": reach, "track": track,
                  "reach_override": reach_ov is not None,
                  "origin_z": robot_origin_z, "top": robot_top, "hand": (hand_lo, hand_hi)},
        "lpm_x": lpm_x, "ll_x": ll_x, "back_wall": back_wall,
        "foup_z": (foup_lo, foup_hi), "z_ok_lpm": z_ok_lpm, "z_ok_ll": z_ok_ll, "z_ok_al": z_ok_al,
        "aligner": aligner,
        "stations": st_res, "paths": path_res, "cycle": cycle,
        "margins": margins, "min_margin": min_margin, "interference": interference,
        "fits": fits, "fit_ok": fit_ok, "verify": verify, "mode": mode, "arm_len": (L1, L2, wst),
        "reach_ok": reach_ok, "n_stations": len(st_res), "ok": ok, "issues": issues,
        "panels": {k: float(inp[k]) for k in ("t_front", "t_side", "t_top")},
        "crit": {k: float(inp[k]) for k in ("crit_ffu", "crit_robot", "crit_clear")},
    }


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
            a1, a2, a3, a4 = 12 * E * I / L ** 3, 6 * E * I / L ** 2, 4 * E * I / L, 2 * E * I / L
            def put(r_, c_, v):
                k[r_][c_] += v
            # 축, 비틀림
            for (p_, q_), v in (((0, 0), EA), ((6, 6), EA), ((0, 6), -EA), ((6, 0), -EA),
                                ((3, 3), GJ), ((9, 9), GJ), ((3, 9), -GJ), ((9, 3), -GJ)):
                put(p_, q_, v)
            # 국부 y 방향 처짐 (z축 회전) / 국부 z 방향 처짐 (y축 회전)
            for (v_, th, s) in ((1, 5, 1.0), (2, 4, -1.0)):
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
        Ff = [F[a] for a in free]
        uf = _solve(Kf, Ff)
        u = [0.0] * n
        for d, v in zip(free, uf):
            u[d] = float(v)
        # 부재 응력
        smax = 0.0; mstress = []
        for (k, T, dofs, S) in cache:
            ug = [u[d] for d in dofs]
            ul = [sum(T[r_][c_] * ug[c_] for c_ in range(12)) for r_ in range(12)]
            f = [sum(k[r_][c_] * ul[c_] for c_ in range(12)) for r_ in range(12)]
            s1 = abs(f[0]) / S["A"] + (abs(f[4]) + abs(f[5])) * S["c"] / S["I"]
            s2 = abs(f[6]) / S["A"] + (abs(f[10]) + abs(f[11])) * S["c"] / S["I"]
            s = max(s1, s2); mstress.append(s); smax = max(smax, s)
        disp = [math.sqrt(u[6 * i] ** 2 + u[6 * i + 1] ** 2 + u[6 * i + 2] ** 2) for i in range(len(self.nodes))]
        return {"u": u, "disp": disp, "stress": mstress, "smax": smax}

    def weight(self):
        return sum(SECTIONS[m[3]]["A"] * self.length(m) for m in self.members) * MAT["rho"]


REINFORCE = {
    "brace": "측면 대각 브레이스 추가",
    "robot_grid": "로봇 바닥 보강재 추가",
    "upgrade": "프로파일 단면 상향 (30×30 → 40×40)",
    "ffu_grid": "FFU 지지 가로재 추가",
    "robot_foot": "로봇 하부 레벨링 풋 추가",
}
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
        fr.line((x, y, 0), (x, y, Hc), "base", sec)
    fr.line((xr, 0, 0), (xr, Dc, 0), "robot_base", sec)
    fr.line((xf, 0, Hc), (xf, Dc, Hc), "ffu_cross", sec)
    if "brace" in applied:
        for x in (0.0, Wc):
            fr.line((x, 0, 0), (x, Dc, zm), "brace", sec)
            fr.line((x, Dc, 0), (x, 0, zm), "brace", sec)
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
               "Wc": Wc, "Dc": Dc, "Hc": Hc, "applied": tuple(applied)}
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
    return {"frame": fr, "res": res, "d_ffu": d_ffu, "d_robot": d_rob, "smax": res["smax"],
            "frame_kg": fk, "total_kg": fk + fr.meta["panel_kg"],
            "applied": tuple(applied)}


def judge(a, crit):
    return {"ffu": a["d_ffu"] <= crit["crit_ffu"], "robot": a["d_robot"] <= crit["crit_robot"],
            "stress": a["smax"] <= MAT["allow"]}


def _score(a, crit):
    return (max(0.0, a["d_ffu"] / crit["crit_ffu"] - 1) + max(0.0, a["d_robot"] / crit["crit_robot"] - 1)
            + max(0.0, a["smax"] / MAT["allow"] - 1))


def auto_reinforce(sz, loads, candidates, max_iter=4, progress=None, goal="weight"):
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
        applied.append(c); cur = a
        hist.append({"step": it, "name": REINFORCE[c], "a": a, "ok": all(judge(a, crit).values())})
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
    rows.append(["고정 부품", FIXED["ffu"]["name"], "1175×650×363.5", 1, "EA", FIXED["ffu"]["mass"], "무게 가정"])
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
        w = csv.writer(f); w.writerow(["elem", "node_i", "node_j", "section", "A(mm2)", "I(mm4)", "J(mm4)", "group"])
        for k, (i, j, tag_, sec) in enumerate(fr.members):
            S = SECTIONS[sec]
            w.writerow([k + 1, i + 1, j + 1, sec, S["A"], S["I"], S["J"], tag_])
    out.append(p)
    return out


# ===========================================================================
# 2-1) 알람 조치 방법, 추천 프레임 크기 (최적 탐색)
# ===========================================================================
def fb_range(p_name="30x30", aligner=False):
    """웨이퍼 높이(FOUP 슬롯, 로드락, 얼라이너)에 핸드가 닿는 프레임 하단 높이 범위"""
    R, L, LL = FIXED["robot"], FIXED["lpm"], FIXED["ll"]
    p = float(p_name.split("x")[0])
    off = p - R["base_z"] + R["hand_z0"]          # 프레임 하단 -> Z0 핸드 높이
    foup_lo = L["pin_top_z"] + L["slot1_above_pin"]
    foup_hi = foup_lo + (L["slots"] - 1) * L["slot_pitch"]
    zs = [LL["wafer_z"]] + ([FIXED["aligner"]["wafer_z"]] if aligner else [])
    lo = max([foup_hi - off - R["z_stroke"]] + [z - off - R["z_stroke"] for z in zs] + [0.0])
    hi = min([foup_lo - off] + [z - off for z in zs])
    return lo, hi


def min_reach_needed(crit_clear):
    """배치를 어떻게 바꿔도 필요한 최소 도달 거리 (정면으로 마주볼 때)"""
    R, L, LL = FIXED["robot"], FIXED["lpm"], FIXED["ll"]
    lpm = L["protrude_in"] + crit_clear + R["swing_r"] + L["wafer_center_depth"]
    ll = R["swing_r"] + crit_clear + LL["wafer_center_depth"]
    return max(lpm, ll)


def _al_on(d):
    return (d.get("aligner_side", "없음") or "없음") != "없음"


def _violation(sz):
    v = 0.0
    for s_ in sz["stations"].values():
        v += max(0.0, s_["reach"] - sz["robot"]["reach"])
    v += sum(max(0.0, sz["crit"]["crit_clear"] - m - 1e-6) for m in sz["margins"].values())
    if not (sz["z_ok_lpm"] and sz["z_ok_ll"] and sz["z_ok_al"]):
        v += 1000.0
    return v


def recommend(inp, layouts=None):
    """배치 유형·로봇 위치·LPM 오프셋·여유·프레임 하단 높이를 탐색해서
    1) 판정 기준 위반이 가장 작고 2) 프레임 부피(W×D×H)가 가장 작은 안을 찾는다."""
    base = dict(inp)
    crit = float(base.get("crit_clear", 20) or 20)
    lo, hi = fb_range(base.get("profile", "30x30"), _al_on(base))
    fb = round((lo + hi) / 2) if lo <= hi else float(base.get("frame_bottom", 100))
    best, n = None, 0
    for lay in (layouts or LAYOUT_TYPES):
        xs = [0.0] if lay == "로봇 주행축" else [float(x) for x in range(-200, 201, 25)]
        offs = [float(o) for o in range(-300, 301, 25)] if lay == "LPM 오프셋" else [float(base.get("lpm_offset", 0) or 0)]
        for rx in xs:
            for off in offs:
                cand = dict(base, layout=lay, robot_x=rx, robot_y="", lpm_offset=off, track_len="", aligner_y="",
                            frame_mode="자동 산출",
                            clear_front=crit, clear_wall=crit, frame_bottom=fb)
                try:
                    sz = size_frame(cand)
                except InputError:
                    continue
                n += 1
                key = (round(_violation(sz), 1), sz["W"] * sz["D"] * sz["H"])
                if best is None or key < best[0]:
                    best = (key, cand, sz)
    if best is None:
        return None
    (viol, vol), cand, sz = best
    return {"inputs": cand, "sz": sz, "violation": viol, "feasible": sz["ok"], "evaluated": n,
            "fb_range": (lo, hi)}


def fixes(sz):
    """판정에 걸린 항목마다 고치는 방법과 바꿀 값을 돌려준다."""
    inp, crit = sz["inputs"], sz["crit"]["crit_clear"]
    out, seen = [], set()
    def add(code, msg, fix, changes=None):
        if (code, fix) in seen:
            return
        seen.add((code, fix))
        out.append({"code": code, "msg": msg, "fix": fix, "changes": changes or {}})
    m = sz["margins"]
    if sz.get("verify"):
        # 내 설계 검증: 내 프레임 치수를 얼마로 바꾸면 되는지 알려준다
        need_W, need_D, need_H = sz["W"], sz["D"], sz["H"]
        for k_, v_ in (("좌측", m["좌측"]), ("우측", m["우측"])):
            if v_ < crit - 1e-6:
                need_W = max(need_W, sz["W"] + 2 * (crit - v_) if not inp.get("user_cx") else sz["W"] + (crit - v_))
        for k_, v_ in sz["fits"]:
            if v_ < -1e-6 and ("LPM" in k_ and "끝" in k_ or "FFU 폭" in k_):
                need_W = max(need_W, sz["W"] - 2 * v_ if "LPM" in k_ else sz["W"] - v_)
            if v_ < -1e-6 and "FFU 깊이" in k_:
                need_D = max(need_D, sz["D"] - v_)
            if v_ < -1e-6 and ("최고점" in k_):
                need_H = max(need_H, sz["H"] - v_)
        if m["후면"] < crit - 1e-6 or m["후면"] < float(inp.get("clear_wall", 50)) - 1e-6:
            need_D = max(need_D, sz["D"] + float(inp.get("clear_wall", 50)) - m["후면"])
        ch = {}
        if need_W > sz["W"] + 1e-6:
            ch["user_W"] = f"{math.ceil(need_W):.0f}"
        if need_D > sz["D"] + 1e-6:
            ch["user_D"] = f"{math.ceil(need_D):.0f}"
        if need_H > sz["H"] + 1e-6:
            ch["user_H"] = f"{math.ceil(need_H):.0f}"
        if ch:
            txt = ", ".join({"user_W": "폭 W", "user_D": "깊이 D", "user_H": "높이 H"}[k] + f" {v}" for k, v in ch.items())
            add("E-FIT", f"내 설계 {sz['W']:.0f}×{sz['D']:.0f}×{sz['H']:.0f}에서 로봇·장비가 안 들어감",
                f"내 설계 프레임을 {txt} mm로", ch)
        if any(k_ == "얼라이너 놓을 빈 공간" and v_ < 0 for k_, v_ in sz["fits"]):
            add("E-FIT", "내 설계 프레임 안에 얼라이너를 놓을 빈 공간이 없음",
                "얼라이너를 '오른쪽 벽'으로 두고 폭이 얼마나 필요한지 보기", {"aligner_side": "오른쪽 벽"})
        for n, s_ in sz["stations"].items():
            if not s_["reach_ok"]:
                add("E-REACH", f"{n}: 손목까지 {s_['q']:.0f} mm 필요 > 팔 길이 {s_['qmax']:.0f} mm",
                    "로봇 링크 길이(부품 설정)를 실제 로봇 값으로 확인하거나, 로봇 위치를 옮기기", {})
        add("INFO", "자동 산출로 바꾸면 이 장비에 맞는 최소 크기를 계산함", "자동 산출로 전환",
            {"frame_mode": "자동 산출"})
        return out
    if m["전면(LPM 돌출부)"] < crit - 1e-6:
        d = crit - m["전면(LPM 돌출부)"]
        if sz["robot"]["y_auto"]:
            add("W-CLR", f"전면 여유 {m['전면(LPM 돌출부)']:.1f} mm < 기준 {crit:g} mm",
                f"로봇–LPM 여유를 {float(inp['clear_front']):g} → {float(inp['clear_front']) + d:g} mm로",
                {"clear_front": f"{float(inp['clear_front']) + d:g}"})
        else:
            add("W-CLR", f"전면 여유 {m['전면(LPM 돌출부)']:.1f} mm < 기준 {crit:g} mm",
                f"로봇 중심 Y를 {sz['robot']['y']:.0f} → {sz['robot']['y'] + d:.0f} mm로 (또는 빈칸 = 자동)",
                {"robot_y": f"{sz['robot']['y'] + d:.0f}"})
    if "얼라이너 전면" in m and m["얼라이너 전면"] < crit - 1e-6:
        if not sz["aligner"]["y_auto"]:
            add("W-CLR", f"얼라이너가 LPM 돌출부와 {m['얼라이너 전면']:.1f} mm (기준 {crit:g} mm)",
                "얼라이너 중심 Y를 빈칸(= 로봇 Y, 자동)으로", {"aligner_y": ""})
        else:
            need = sz["aligner"]["y"] + (crit - m["얼라이너 전면"])
            add("W-CLR", f"얼라이너가 LPM 돌출부와 {m['얼라이너 전면']:.1f} mm (기준 {crit:g} mm)",
                f"얼라이너 중심 Y를 {need:.0f} mm로", {"aligner_y": f"{need:.0f}"})
    others = {k: v for k, v in m.items() if not k.startswith("전면") and not k.startswith("얼라이너")}
    k_min = min(others, key=others.get)
    if others[k_min] < crit - 1e-6:
        if k_min in ("좌측", "우측") and abs(sz["robot"]["x"]) > 0 and sz["layout"] != "로봇 주행축":
            add("W-CLR", f"{k_min} 여유 {others[k_min]:.1f} mm < 기준 {crit:g} mm",
                f"로봇 중심 X를 {sz['robot']['x']:g} → 0 mm로 (가운데)", {"robot_x": "0"})
        else:
            need = float(inp["clear_wall"]) + (crit - others[k_min])
            add("W-CLR", f"{k_min} 여유 {others[k_min]:.1f} mm < 기준 {crit:g} mm",
                f"로봇–벽 여유를 {float(inp['clear_wall']):g} → {need:g} mm로", {"clear_wall": f"{need:g}"})
    bad = [n_ for n_, s_ in sz["stations"].items() if not s_["ok"]]
    if bad:
        worst = max(bad, key=lambda n_: sz["stations"][n_]["reach"])
        need = sz["stations"][worst]["reach"]
        reach = sz["robot"]["reach"]
        floor = min_reach_needed(crit)
        if floor > reach + 1e-6:
            dl = (floor - reach) / 2
            add("E-REACH", f"{len(bad)}개 위치 도달 불가 (최대 {need:.0f} mm 필요 > 로봇 {reach:.0f} mm)",
                f"배치만으로는 해결 불가: 어떤 배치든 최소 {floor:.0f} mm 필요 → 로봇 링크를 각각 +{dl:.0f} mm 늘리는 안을 "
                f"검토하거나 가정값(웨이퍼 중심 깊이) 확인. 검토용 도달 거리를 {math.ceil(floor / 10) * 10:.0f} mm로 넣어 확인",
                {"reach_override": f"{math.ceil(floor / 10) * 10:.0f}"})
        else:
            add("E-REACH", f"{', '.join(bad)} 도달 불가 (최대 {need:.0f} mm 필요 > 로봇 {reach:.0f} mm)",
                "배치를 바꾸면 해결 가능 → [추천안 적용]으로 도달 가능한 배치를 적용", {"__recommend__": "1"})
    if not (sz["z_ok_lpm"] and sz["z_ok_ll"] and sz["z_ok_al"]):
        lo, hi = fb_range(sz["profile"], sz["aligner"] is not None)
        if lo <= hi:
            mid = round((lo + hi) / 2)
            add("E-Z", f"핸드 높이 {sz['robot']['hand'][0]:.0f}~{sz['robot']['hand'][1]:.0f} mm가 웨이퍼 높이를 못 덮음",
                f"프레임 하단 높이를 {float(inp['frame_bottom']):g} → {mid} mm로 (가능 범위 {lo:.0f}~{hi:.0f} mm)",
                {"frame_bottom": str(mid)})
        else:
            add("E-Z", "어떤 프레임 하단 높이로도 FOUP와 로드락 높이를 동시에 덮을 수 없음",
                "로드락·얼라이너 웨이퍼 높이(부품 설정)나 로봇 Z 스트로크를 확인")
    return out



# ---- teammate's saved part settings (parts_config.json), applied like load_parts_config() in the original
def _setp(part, key, value):
    d = FIXED[part]
    k, _, i = key.partition(".")
    if i:
        t = list(d[k]); t[int(i)] = float(value); d[k] = tuple(t)
    else:
        d[k] = float(value)


import copy as _cp
FIXED_BUILTIN = _cp.deepcopy(FIXED)      # values built into the teammate's program (robot v10 etc.)
PART_FILES = {}
try:
    _cfg = json.loads((Path(__file__).resolve().parent.parent / "assets" / "team_frame_auto" / "parts_config.json").read_text(encoding="utf-8"))
    for _part, _vals in _cfg.get("params", {}).items():
        for _k, _v in (_vals.items() if _part in FIXED else []):
            try:
                _setp(_part, _k, _v)
            except Exception:
                pass
    PART_FILES = _cfg.get("files", {})
except Exception:
    pass
FIXED_SAVED = _cp.deepcopy(FIXED)        # after the teammate's saved part settings


def use_parts(which):
    """'saved' = teammate's parts_config.json applied (default, what their program shows), 'builtin' = built-in values"""
    src = FIXED_SAVED if which != "builtin" else FIXED_BUILTIN
    for k in FIXED:
        FIXED[k] = _cp.deepcopy(src[k])
