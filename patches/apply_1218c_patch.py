# -*- coding: utf-8 -*-
"""EFEM Configurator 엔진에 12/18 기준(1218c)을 적용하는 패치

  1. 벽–ATM 최소 여유 간격 15 → 5 mm  (layout.py clear 기본값, CLEAR / crit_clear 20 → 5)
  2. 기준 깊이 = 최종 모델 내부 790 (바깥 850), 자동 깊이 식의 추가 5 mm 제거
  3. 얼라이너 척을 로봇 쪽으로 (회전 = 접근 방향 + 90°)

사용법: 이 파일을 프로그램 폴더(EFEM_Configurator, 안에 engine 폴더가 있는 곳)에 넣고
        그 폴더에서  python apply_1218c_patch.py
원본은 engine/*.py.bak_1218c 로 남는다. 두 번 실행해도 안전하다.
"""
import os, re, shutil, sys

HERE = os.path.dirname(os.path.abspath(__file__))
ENG = sys.argv[1] if len(sys.argv) > 1 else os.path.join(HERE, "engine")

EDITS = {
    "layout.py": [
        ("최소 여유 기본값 15 → 5 mm",
         r'("clear":\s*\{[^}]*?"default":\s*)15(\s*,)', r'\g<1>5\g<2>', r'clear.*"default":\s*5\s*,'),
        ("CLEAR 상수 15 → 5 mm",
         r'^CLEAR\s*=\s*15\.0', 'CLEAR = 5.0', r'^CLEAR\s*=\s*5\.0'),
        ("기준 깊이 바깥 790 → 850 (내부 790)",
         r'("D_team":\s*)790\.0', r'\g<1>850.0', r'"D_team":\s*850\.0'),
        ("자동 깊이 식의 추가 5 mm 제거",
         r'D_in_need\s*=\s*2\s*\*\s*\(r_sw\s*\+\s*_clr\(\)\s*\+\s*5\)', 'D_in_need = 2 * (r_sw + _clr())',
         r'D_in_need\s*=\s*2\s*\*\s*\(r_sw\s*\+\s*_clr\(\)\)'),
        ("얼라이너 척 로봇 쪽 (팀 테이블 위)",
         r'ox, oy = _rot\(\(0\.0, -wy\), a_head\)(\s*\n\s*base = \(ax, ay_w\))', r'ox, oy = _rot((0.0, -wy), a_head + 90.0)\g<1>',
         r'ox, oy = _rot\(\(0\.0, -wy\), a_head \+ 90\.0\)\s*\n\s*base = \(ax, ay_w\)'),
        ("얼라이너 척 로봇 쪽 (회전)",
         r'a_rot = a_head(\s)(?!\+)', r'a_rot = a_head + 90.0\g<1>', r'a_rot = a_head \+ 90\.0'),
    ],
    "frame_fem.py": [
        ("판정 기준 crit_clear 20 → 5 mm", r'("crit_clear":\s*)20\.0', r'\g<1>5.0', r'"crit_clear":\s*5\.0'),
    ],
    "team_frame_auto.py": [
        ("판정 기준 crit_clear 20 → 5 mm", r'("crit_clear":\s*)20\.0', r'\g<1>5.0', r'"crit_clear":\s*5\.0'),
    ],
    os.path.join("..", "web", "app.js"): [
        ("화면 구조해석 여유 기본값 15 → 5 mm", r'(crit_clear:\s*\+params\.clear\s*\|\|\s*)15', r'\g<1>5',
         r'crit_clear:\s*\+params\.clear\s*\|\|\s*5\b'),
    ],
}


def main():
    if not os.path.isdir(ENG):
        print("engine 폴더를 찾지 못했습니다:", ENG)
        print("이 파일을 EFEM_Configurator 폴더(engine 폴더 옆)에 두고 실행하세요.")
        sys.exit(1)
    bad = 0
    for fn, edits in EDITS.items():
        path = os.path.join(ENG, fn)
        if not os.path.exists(path):
            print(f"[없음] {fn}")
            continue
        src = open(path, encoding="utf-8").read()
        new = src
        for label, pat, rep, done in edits:
            if re.search(done, new, flags=re.M):
                print(f"[이미 적용] {fn}: {label}")
                continue
            new2, n = re.subn(pat, rep, new, count=1, flags=re.M)
            if n:
                print(f"[적용]     {fn}: {label}")
                new = new2
            else:
                print(f"[못 찾음]  {fn}: {label}  ← 코드가 달라 직접 확인 필요")
                bad += 1
        if new != src:
            bak = path + ".bak_1218c"
            if not os.path.exists(bak):
                shutil.copy2(path, bak)
            open(path, "w", encoding="utf-8").write(new)
    print("\n완료." if not bad else f"\n{bad}개 항목을 찾지 못했습니다. 위 [못 찾음] 줄을 확인하세요.")


if __name__ == "__main__":
    main()
