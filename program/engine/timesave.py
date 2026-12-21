"""Time saving vs manual work (rubric item 4, L4: quantified effect).

Manual times are ESTIMATES (추정, 재희 workflow) until the team replaces them with their own measured CATIA/NFX times:
edit MANUAL_MIN below or put output/manual_baseline.json {"계산": 30, ...} next to the program.
Program times = measured averages from output/run_log.csv (elapsed_s per action) and the dataset sweeps.
"""
import csv, json, os

# minutes per job by hand = ESTIMATE from 재희's own workflow (CATIA V5 + MIDAS NFX, skilled designer), not measured.
# Each entry: (minutes, what, [(step, minutes), ...])  -> the steps add up to the minutes.
MANUAL_MIN = {
    "계산": (70, "CATIA에서 배치 1안 수정 + DMU 간섭·리치 확인", [
        ("ATM 로봇 링크 길이(리치)·Z 스트로크 파라미터 수정, 조립 구속 업데이트", 10),
        ("EFEM 깊이 변경: 프레임 Y 방향 부재 8개 + 측면·바닥 패널 길이 수정", 20),
        ("LPM 2대 위치(피치·높이) 이동 + 전면 패널 창 위치 수정", 15),
        ("DMU: 스테이션 5곳(FOUP 2·얼라이너·로드락 2) 집기 자세 + 경로 간섭 검사", 15),
        ("최소 여유·도달 거리 측정, 결과 기록", 10)]),
    "구조해석": (55, "NFX 프레임 빔 모델 작성 → 정적·모드 해석 → 결과 정리", [
        ("절점·빔 요소 작성 (부재 약 30개, 좌표 입력)", 20),
        ("단면·재질 지정", 5),
        ("하중(FFU 4점·로봇·동작 하중·LPM·자중) + 캐스터 구속", 10),
        ("선형 정적 + 모드 해석 실행", 5),
        ("변위·축력·모멘트 표 읽기, 응력 계산, 판정 정리", 15)]),
    "자동보강": (135, "보강안 추가 → 재해석 → 비교를 6회 반복 (프로그램 기본 조건 6단계)", [
        ("1회 = 보강안 모델 수정 10분 (부재 추가·단면 변경·구속) + 재해석·결과 읽기 10분, × 6회", 120),
        ("보강 전후 비교표·최종안 정리", 15)]),
    "STEP": (35, "CATIA 어셈블리에 팀 STEP 7개 배치·조립 후 STEP 저장", [
        ("로봇·LPM 2·FOUP 2·얼라이너·FFU 불러와 좌표 맞춰 구속 (7개 × 4분)", 28),
        ("트리 정리·STEP 저장", 7)]),
    "파트리스트": (30, "팀 BOM 요약 대수 수정 + 탭별 수량·금액 확인", [
        ("요약 탭 장비 대수 수정 (LPM·얼라이너 유무)", 5),
        ("장비 탭 5개 수량·금액 확인", 20),
        ("파일 저장·공유", 5)]),
    "데이터셋 1건": (260, "AI 학습 데이터 1건 = 배치 검증 70 + 구조해석 55 + 자동 보강 135 (위 세 작업 합)", [
        ("배치 검증", 70), ("구조해석", 55), ("자동 보강", 135)]),
}
NOTE = ("수작업 시간은 추정값입니다 (재희 작업 흐름 기준, 숙련 설계자 1명, 실측 아님). 단계별 근거는 각 행을 펼쳐 보세요. "
        "팀 실측값이 생기면 output/manual_baseline.json에 작업별 분 단위로 넣으면 바뀝니다.")


def baseline(out_dir):
    b = {k: {"min": v[0], "what": v[1], "steps": v[2], "assumed": True} for k, v in MANUAL_MIN.items()}
    p = os.path.join(out_dir, "manual_baseline.json")
    if os.path.exists(p):
        try:
            for k, v in json.load(open(p, encoding="utf-8")).items():
                if k in b:
                    b[k].update(min=float(v), assumed=False)
        except Exception:
            pass
    return b


def table(out_dir, log_csv, sweeps):
    b = baseline(out_dir)
    acc = {}
    if os.path.exists(log_csv):
        with open(log_csv, encoding="utf-8-sig") as f:
            for r in csv.DictReader(f):
                k = r.get("action", "")
                try:
                    t = float(r.get("elapsed_s") or "")
                except ValueError:
                    continue
                acc.setdefault(k, []).append(t)
    n_cases = sum(s.get("n", 0) for s in sweeps); t_cases = sum(s.get("elapsed_s", 0) for s in sweeps)
    if n_cases:
        acc["데이터셋 1건"] = [t_cases / n_cases] * n_cases
    rows = []; tot_manual = tot_prog = 0.0
    for k, v in b.items():
        ts = acc.get(k, [])
        n = len(ts); avg = sum(ts) / n if n else None
        man_s = v["min"] * 60
        row = {"job": k, "what": v["what"], "steps": v["steps"] if v["assumed"] else [], "manual_min": v["min"], "assumed": v["assumed"], "n": n,
               "prog_s": round(avg, 2) if avg is not None else None,
               "saving_pct": round(100 * (1 - avg / man_s), 2) if avg is not None else None,
               "saved_h": round(n * (man_s - avg) / 3600, 1) if avg is not None else 0}
        if n:
            tot_manual += n * man_s; tot_prog += n * avg
        rows.append(row)
    return {"rows": rows, "total": {"manual_h": round(tot_manual / 3600, 1), "prog_h": round(tot_prog / 3600, 2),
                                    "saved_h": round((tot_manual - tot_prog) / 3600, 1)},
            "note": NOTE}
