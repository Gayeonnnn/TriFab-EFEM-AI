"""Writes ai/train_elice.ipynb (run once by the developer; the notebook itself is what goes to Elice)."""
import os
import nbformat as nbf

HERE = os.path.dirname(os.path.abspath(__file__))
nb = nbf.v4.new_notebook()
C = []
md = lambda s: C.append(nbf.v4.new_markdown_cell(s.strip()))
code = lambda s: C.append(nbf.v4.new_code_cell(s.strip()))

md("""
# TriFab EFEM Configurator · AI 학습 노트북 (엘리스 GPU)

첨단AX 반도체장비 카티아설계·해석 AI 캠프 1회차 · 1차 프로젝트 · 3조 TriFab

**목적 (평가기준 ④ L3·L4):** 자동화 프로그램이 계산한 설계 데이터셋으로 AI를 학습하고, 학습된 AI로 최적 설계 후보를 찾은 뒤
프로그램 엔진으로 다시 확인합니다. 설계 → 해석 → AI → 최적화(의사결정) 흐름이 이 노트북 하나에서 끝납니다.

**순서 (GPU 기준 약 10~20분)**
1. 이 노트북, `dataset.csv`, `engine/` 폴더, `assets/` 폴더를 엘리스 주피터의 같은 폴더에 올립니다 (인계 zip을 그대로 풀면 됩니다).
2. 런타임을 GPU로 두고 위에서부터 셀을 차례로 실행합니다.
3. `elice_out/` 폴더의 결과를 모두 내려받습니다.
   - `efem_ai_model.json` : 프로그램에 넣을 모델 (`EFEM_Configurator/models/`)
   - `metrics.csv`, `hparam_search.csv` : 성능표, 하이퍼파라미터 비교표
   - `parity_before.png`, `parity_after.png`, `r2_compare.png`, `hparam_r2.png`, `loss_curve.png`, `optimization.png` : 그래프
   - `top10_ai_designs.csv` : AI가 찾은 최적 설계 후보 10개와 엔진 확인 결과

**AI가 배우는 것**
- 입력 12개: 배치 변수 7개 (로봇 리치, Z 스트로크, 트윈척, 받침대 높이, LPM 배치, 로드포트 높이, 얼라이너 위치)
  + 구조 변수 5개 (FFU 무게, 로봇 무게, 로봇 반력, LPM 무게, 프레임 프로파일 30×30/40×40)
- 보강 전 결과: 최소 여유, EFEM 깊이, ATM 왕복 시간, 프레임 최대 변위, FFU·로봇 장착부 변위, 최대 응력, 1차 고유진동수
- 자동 보강 후 결과: 보강 부재 수, 보강 후 변위·응력·고유진동수·프레임 중량
- 판정(분류): 배치 검증 통과 여부, 보강 후 구조 판정 통과 여부, 보강에 40×40 프로파일 승급이 필요한지
- 데이터에서 값이 하나뿐인 열(예: 모든 경우 같은 값)은 배울 것이 없으므로 자동으로 빼고, 빠진 열을 출력합니다.
""")
code("""
# 0. 설정
DATA = "dataset.csv"
OUT = "elice_out"
SEED = 2026
EPOCHS = 600            # 최종 학습
HP_EPOCHS = 250         # 하이퍼파라미터 비교용 (짧게)
N_OPT = 200_000         # AI 최적화에서 AI에게 물어볼 설계 조합 수
TOP_N = 10
import os, sys, json, time, datetime
os.makedirs(OUT, exist_ok=True)
T_START = time.time()
""")
code("""
# 1. 라이브러리 설치 · 불러오기 (엘리스 새 인스턴스에는 numpy도 없어서 함께 설치)
%pip install -q numpy torch pandas scikit-learn matplotlib
import numpy as np, pandas as pd
import torch, torch.nn as nn
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from sklearn.model_selection import train_test_split
from sklearn.metrics import r2_score, mean_absolute_error, accuracy_score
from sklearn.ensemble import HistGradientBoostingRegressor, HistGradientBoostingClassifier
DEV = torch.device("cuda" if torch.cuda.is_available() else "cpu")
GPU = torch.cuda.get_device_name(0) if torch.cuda.is_available() else "CPU"
print("장치:", DEV, GPU, "| torch", torch.__version__)
torch.manual_seed(SEED); np.random.seed(SEED)
plt.rcParams["axes.unicode_minus"] = False
""")
md("""
## 2. 데이터 읽기
`in_*` = 설계 변수(문제), `out_*` = 프로그램 엔진이 계산한 결과(정답), `out_rf_*` = 자동 보강 후 결과, `t_*` = 계산 시간.
""")
code("""
df = pd.read_csv(DATA, encoding="utf-8-sig")
NUM = ["in_reach_mm", "in_z_stroke_mm", "in_twin_chuck", "in_pedestal_mm", "in_lp_height_mm",
       "in_ffu_kg", "in_robot_kg", "in_robot_force_n", "in_lpm_kg"]
CAT = {"in_lpm_layout": ["left", "right", "split"], "in_aligner_pos": ["auto", "left", "right"], "in_profile": ["30x30", "40x40"]}
REG_BEFORE = ["out_min_clear_mm", "out_efem_D_mm", "out_t_cycle_s", "out_fem_dmax_mm", "out_fem_d_ffu_mm",
              "out_fem_d_robot_mm", "out_fem_smax_mpa", "out_fem_f1_hz"]
REG_AFTER = ["out_rf_n", "out_rf_dmax_mm", "out_rf_d_ffu_mm", "out_rf_d_robot_mm", "out_rf_smax_mpa", "out_rf_f1_hz", "out_rf_frame_kg"]
CLS = ["out_ok", "out_rf_ok", "out_rf_upgrade"]
df = df.dropna(subset=NUM + list(CAT) + REG_BEFORE + REG_AFTER + CLS).reset_index(drop=True)
const = [t for t in REG_BEFORE + REG_AFTER + CLS if df[t].nunique() < 2]
REG_BEFORE = [t for t in REG_BEFORE if t not in const]; REG_AFTER = [t for t in REG_AFTER if t not in const]
REG = REG_BEFORE + REG_AFTER; CLS = [t for t in CLS if t not in const]
print("값이 하나뿐이라 학습에서 뺀 열:", const or "없음", "→ 그 값:", {t: df[t].iloc[0] for t in const})
print(len(df), "건 · 배치 검증 통과", round(df.out_ok.mean() * 100, 1), "% · 보강 후 구조 통과", round(df.out_rf_ok.mean() * 100, 1),
      "% · 40×40 승급 필요", round(df.out_rf_upgrade.mean() * 100, 1), "%")
print("엔진 1건 평균 계산 시간:", round(df.t_total_s.mean(), 3), "s (검증 + 구조해석 + 자동 보강)")
""")
code("""
def featurize(d):
    x = [d[c].astype(float).values[:, None] for c in NUM]
    for c, vals in CAT.items():
        x += [(d[c].astype(str) == v).astype(float).values[:, None] for v in vals]
    return np.hstack(x)

X = featurize(df); Y = df[REG].values.astype(float); Yc = df[CLS].values.astype(float)
idx_all = np.arange(len(df))
idx_tr, idx_te = train_test_split(idx_all, test_size=0.2, random_state=SEED, stratify=Yc[:, 0])
idx_fit, idx_val = train_test_split(idx_tr, test_size=0.125, random_state=SEED, stratify=Yc[idx_tr, 0])   # 70 / 10 / 20
x_mean, x_std = X[idx_tr].mean(0), X[idx_tr].std(0) + 1e-9
y_mean, y_std = Y[idx_tr].mean(0), Y[idx_tr].std(0) + 1e-9
Xn = (X - x_mean) / x_std; Yn = (Y - y_mean) / y_std
print("학습", len(idx_fit), "/ 검증", len(idx_val), "/ 시험", len(idx_te), "· 입력 특성", X.shape[1], "· 회귀 출력", len(REG))
""")
md("""
## 3. 하이퍼파라미터 비교 (자동)
모델 크기 3가지 × 학습률 2가지 = 6가지 설정을 짧게 학습해 **검증 세트** 평균 R²로 비교합니다. 가장 좋은 설정으로 최종 학습합니다.
""")
code("""
def mlp(n_in, n_out, hidden):
    L, d = [], n_in
    for h in hidden:
        L += [nn.Linear(d, h), nn.ReLU()]; d = h
    return nn.Sequential(*L, nn.Linear(d, n_out)).to(DEV)

def train(model, x, y, tr, va, loss_fn, epochs, lr, bs=256):
    xt = torch.tensor(x[tr], dtype=torch.float32, device=DEV); yt = torch.tensor(y[tr], dtype=torch.float32, device=DEV)
    xv = torch.tensor(x[va], dtype=torch.float32, device=DEV); yv = torch.tensor(y[va], dtype=torch.float32, device=DEV)
    opt = torch.optim.AdamW(model.parameters(), lr=lr, weight_decay=1e-4)
    sch = torch.optim.lr_scheduler.CosineAnnealingLR(opt, epochs)
    hist, best = [], (1e9, None)
    for ep in range(epochs):
        model.train(); perm = torch.randperm(len(xt), device=DEV)
        for i in range(0, len(xt), bs):
            b = perm[i:i + bs]; opt.zero_grad(); l = loss_fn(model(xt[b]), yt[b]); l.backward(); opt.step()
        sch.step(); model.eval()
        with torch.no_grad():
            lt, lv = loss_fn(model(xt), yt).item(), loss_fn(model(xv), yv).item()
        hist.append((lt, lv))
        if lv < best[0]:
            best = (lv, {k: v.detach().clone() for k, v in model.state_dict().items()})
    model.load_state_dict(best[1])
    return hist

def predict_reg(model, idx):
    with torch.no_grad():
        return model(torch.tensor(Xn[idx], dtype=torch.float32, device=DEV)).cpu().numpy() * y_std + y_mean

GRID = [((64, 64), 3e-3), ((64, 64), 1e-3), ((128, 128, 64), 3e-3), ((128, 128, 64), 1e-3), ((256, 256, 128), 2e-3), ((256, 256, 128), 7e-4)]
hp_rows = []
for hidden, lr in GRID:
    t0 = time.time(); torch.manual_seed(SEED)
    m = mlp(X.shape[1], len(REG), hidden); train(m, Xn, Yn, idx_fit, idx_val, nn.MSELoss(), HP_EPOCHS, lr)
    P = predict_reg(m, idx_val)
    r2 = [r2_score(Y[idx_val, j], P[:, j]) for j in range(len(REG))]
    hp_rows.append({"hidden": "-".join(map(str, hidden)), "lr": lr, "val_R2_mean": float(np.mean(r2)), "val_R2_min": float(np.min(r2)),
                    "params": sum(p.numel() for p in m.parameters()), "train_s": round(time.time() - t0, 1)})
    print(hp_rows[-1])
hp = pd.DataFrame(hp_rows); hp.to_csv(f"{OUT}/hparam_search.csv", index=False, encoding="utf-8-sig")
best = hp.sort_values("val_R2_mean", ascending=False).iloc[0]
BEST_HIDDEN, BEST_LR = tuple(int(v) for v in best.hidden.split("-")), float(best.lr)
print("최적 설정:", BEST_HIDDEN, BEST_LR)
fig, ax = plt.subplots(figsize=(8, 3.6))
lab = [f"{r.hidden}\\nlr {r.lr:g}" for r in hp.itertuples()]
ax.bar(range(len(hp)), hp.val_R2_mean, color=["#1d4ed8" if (r.hidden == best.hidden and r.lr == best.lr) else "#94a3b8" for r in hp.itertuples()])
ax.set_xticks(range(len(hp))); ax.set_xticklabels(lab, fontsize=8); ax.set_ylabel("validation R2 (mean of {len(REG)} targets)")
ax.set_ylim(max(0, hp.val_R2_mean.min() - 0.02), 1.0); ax.set_title("Hyper-parameter search (MLP)"); fig.tight_layout(); fig.savefig(f"{OUT}/hparam_r2.png", dpi=150)
hp
""")
md("""
## 4. 최종 학습 (최적 설정) + 비교 모델(GBM)
""")
code("""
t0 = time.time(); torch.manual_seed(SEED)
reg = mlp(X.shape[1], len(REG), BEST_HIDDEN); h_reg = train(reg, Xn, Yn, idx_fit, idx_val, nn.MSELoss(), EPOCHS, BEST_LR)
cls = mlp(X.shape[1], len(CLS), (128, 128, 64)); h_cls = train(cls, Xn, Yc, idx_fit, idx_val, nn.BCEWithLogitsLoss(), EPOCHS, 2e-3)
t_train = time.time() - t0
print(f"최종 학습 {t_train:.1f} s ({GPU})")
P = predict_reg(reg, idx_te); T = Y[idx_te]
with torch.no_grad():
    Pc = torch.sigmoid(cls(torch.tensor(Xn[idx_te], dtype=torch.float32, device=DEV))).cpu().numpy()
G = np.column_stack([HistGradientBoostingRegressor(random_state=SEED).fit(X[idx_tr], Y[idx_tr, j]).predict(X[idx_te]) for j in range(len(REG))])
Gc = np.column_stack([HistGradientBoostingClassifier(random_state=SEED).fit(X[idx_tr], Yc[idx_tr, j]).predict(X[idx_te]) for j in range(len(CLS))])
rows = []
def r2s(a, b):  # 시험 데이터에서 값이 하나뿐이면 R2를 계산할 수 없음 → NaN
    return r2_score(a, b) if np.std(a) > 1e-12 else np.nan
for j, t in enumerate(REG):
    rows.append({"target": t, "group": "보강 전" if t in REG_BEFORE else "보강 후",
                 "MLP_R2": r2s(T[:, j], P[:, j]), "MLP_MAE": mean_absolute_error(T[:, j], P[:, j]),
                 "GBM_R2": r2s(T[:, j], G[:, j]), "GBM_MAE": mean_absolute_error(T[:, j], G[:, j])})
acc = {}
for j, t in enumerate(CLS):
    acc[t] = (accuracy_score(Yc[idx_te, j], Pc[:, j] > 0.5), accuracy_score(Yc[idx_te, j], Gc[:, j]))
    rows.append({"target": t + " (정확도)", "group": "판정", "MLP_R2": acc[t][0], "MLP_MAE": np.nan, "GBM_R2": acc[t][1], "GBM_MAE": np.nan})
met = pd.DataFrame(rows); met.to_csv(f"{OUT}/metrics.csv", index=False, encoding="utf-8-sig")
met.round(4)
""")
code("""
NAMES = {"out_min_clear_mm": "min clearance [mm]", "out_efem_D_mm": "EFEM depth [mm]", "out_t_cycle_s": "ATM cycle [s]",
         "out_fem_dmax_mm": "max disp [mm]", "out_fem_d_ffu_mm": "FFU disp [mm]", "out_fem_d_robot_mm": "robot disp [mm]",
         "out_fem_smax_mpa": "max stress [MPa]", "out_fem_f1_hz": "1st mode [Hz]", "out_rf_n": "reinforce members [ea]",
         "out_rf_dmax_mm": "max disp after [mm]", "out_rf_d_ffu_mm": "FFU disp after [mm]", "out_rf_d_robot_mm": "robot disp after [mm]",
         "out_rf_smax_mpa": "max stress after [MPa]", "out_rf_f1_hz": "1st mode after [Hz]", "out_rf_frame_kg": "frame mass after [kg]"}
def parity(targets, fname, title):
    n = len(targets); cols = 4; rws = (n + cols - 1) // cols
    fig, axs = plt.subplots(rws, cols, figsize=(16, 4 * rws))
    for ax in axs.ravel()[n:]: ax.axis("off")
    for t, ax in zip(targets, axs.ravel()):
        j = REG.index(t); ax.scatter(T[:, j], P[:, j], s=6, alpha=.5, c="#1d4ed8")
        lo, hi = min(T[:, j].min(), P[:, j].min()), max(T[:, j].max(), P[:, j].max()); ax.plot([lo, hi], [lo, hi], "k--", lw=1)
        r = met[met.target == t].iloc[0]; ax.set_title(f"{NAMES[t]}\\nR2={r.MLP_R2:.3f}  MAE={r.MLP_MAE:.3g}", fontsize=10)
        ax.set_xlabel("engine"); ax.set_ylabel("AI (MLP)")
    fig.suptitle(f"{title} - MLP {'-'.join(map(str, BEST_HIDDEN))}, {GPU}, test {len(idx_te)} cases"); fig.tight_layout(); fig.savefig(f"{OUT}/{fname}", dpi=150)
parity(REG_BEFORE, "parity_before.png", "Before reinforcement")
parity(REG_AFTER, "parity_after.png", "After automatic reinforcement")
fig2, ax = plt.subplots(figsize=(12, 4)); w = .38; xx = np.arange(len(REG))
ax.bar(xx - w / 2, met.MLP_R2[:len(REG)], w, label="MLP (PyTorch)", color="#1d4ed8"); ax.bar(xx + w / 2, met.GBM_R2[:len(REG)], w, label="GBM (sklearn)", color="#94a3b8")
ax.set_xticks(xx); ax.set_xticklabels([NAMES[t] for t in REG], rotation=30, ha="right", fontsize=8); ax.set_ylabel("R2 (test)")
ax.set_ylim(min(0.8, float(np.nanmin(met.MLP_R2[:len(REG)])) - 0.02), 1.01); ax.legend(); fig2.tight_layout(); fig2.savefig(f"{OUT}/r2_compare.png", dpi=150)
fig3, ax = plt.subplots(figsize=(6, 4)); hr = np.array(h_reg)
ax.semilogy(hr[:, 0], label="train"); ax.semilogy(hr[:, 1], label="validation"); ax.set_xlabel("epoch"); ax.set_ylabel("MSE (scaled)"); ax.legend()
fig3.tight_layout(); fig3.savefig(f"{OUT}/loss_curve.png", dpi=150)
print("그래프 저장 완료")
""")
md("""
## 5. AI 최적 설계 탐색 (GPU) → 엔진으로 최종 확인
AI에게 설계 조합 20만 개를 한 번에 물어보고, 아래 조건을 모두 만족하는 후보 중 점수가 좋은 10개를 뽑습니다.
- 하중(FFU·로봇·LPM 무게, 로봇 반력)은 프로그램 기본값으로 고정하고, 배치 변수 7개 + 프로파일을 바꿔 봅니다.
- 배치 검증 통과 확률 ≥ 0.9 (MLP · GBM 둘 다), 보강 후 구조 통과 확률 ≥ 0.9, 예측 최소 여유 ≥ 5 mm
- 점수 = 리치 작게(40 %) + 최소 여유 크게(30 %) + 보강 후 최대 변위 작게(30 %)

뽑힌 10개는 `engine/`(자동화 프로그램과 같은 계산 엔진)으로 다시 계산해 AI 예측이 맞는지 확인합니다.
""")
code("""
RANGES = {"in_reach_mm": (900, 1100, 5), "in_z_stroke_mm": (250, 600, 10), "in_pedestal_mm": (0, 300, 10), "in_lp_height_mm": (850, 950, 5)}
rng = np.random.default_rng(SEED)
cand = pd.DataFrame({k: lo + st * rng.integers(0, int((hi - lo) // st) + 1, N_OPT) for k, (lo, hi, st) in RANGES.items()})
cand["in_twin_chuck"] = rng.integers(0, 2, N_OPT)
cand["in_lpm_layout"] = rng.choice(["left", "right", "split"], N_OPT)
cand["in_aligner_pos"] = rng.choice(["auto", "left", "right"], N_OPT)
cand["in_profile"] = rng.choice(["30x30", "40x40"], N_OPT)
LOADS = {"in_ffu_kg": 70, "in_robot_kg": 70, "in_robot_force_n": 100, "in_lpm_kg": 0}   # 프로그램 기본 하중
for k, v in LOADS.items(): cand[k] = v
t0 = time.time()
xc = torch.tensor((featurize(cand) - x_mean) / x_std, dtype=torch.float32, device=DEV)
with torch.no_grad():
    pr = torch.cat([reg(xc[i:i + 50_000]) for i in range(0, N_OPT, 50_000)]).cpu().numpy() * y_std + y_mean
    pc = torch.cat([torch.sigmoid(cls(xc[i:i + 50_000])) for i in range(0, N_OPT, 50_000)]).cpu().numpy()
t_opt = time.time() - t0
for j, t in enumerate(REG): cand["ai_" + t] = pr[:, j]
for j, t in enumerate(CLS): cand["ai_p_" + t] = pc[:, j]
# 여유 기준 5 mm = 최소 여유 예측 오차(MAE 약 4 mm)만큼 안전 여유. 배치 통과는 MLP와 GBM 둘 다 0.9 이상일 때만 (경계 근처 오판 줄이기)
MIN_PROB, MIN_CLEAR = 0.9, 5.0
gb_ok = HistGradientBoostingClassifier(random_state=SEED).fit(X[idx_tr], Yc[idx_tr, CLS.index("out_ok")])
cand["gbm_p_out_ok"] = gb_ok.predict_proba(featurize(cand))[:, 1]
ok = (cand.ai_p_out_ok >= MIN_PROB) & (cand.gbm_p_out_ok >= MIN_PROB) & (cand.ai_out_min_clear_mm >= MIN_CLEAR)
if "ai_p_out_rf_ok" in cand: ok &= cand.ai_p_out_rf_ok >= MIN_PROB
f = cand[ok].copy()
nz = lambda s: (s - s.min()) / (s.max() - s.min() + 1e-9)
f["score"] = 0.4 * nz(f.in_reach_mm) + 0.3 * (1 - nz(f.ai_out_min_clear_mm)) + 0.3 * nz(f.ai_out_rf_dmax_mm)
top = f.sort_values("score").drop_duplicates(subset=list(RANGES) + ["in_twin_chuck", "in_lpm_layout", "in_aligner_pos", "in_profile"]).head(TOP_N).reset_index(drop=True)
print(f"AI 평가 {N_OPT:,}건 {t_opt:.2f} s ({GPU}) → 조건 만족 {ok.sum():,}건 → 상위 {len(top)}개")
top[list(RANGES) + ["in_twin_chuck", "in_lpm_layout", "in_aligner_pos", "in_profile", "ai_out_min_clear_mm", "ai_out_rf_dmax_mm", "ai_p_out_ok", "score"]].round(3)
""")
code("""
# 엔진으로 최종 확인 (engine/ 폴더가 같은 곳에 있어야 함, 1건 약 1 s)
hit = None
if len(top) == 0:
    print("조건을 만족하는 후보가 없어 엔진 확인을 건너뜁니다 (데이터가 적거나 학습이 덜 된 경우).")
else:
  try:
    sys.path.insert(0, os.getcwd())
    from engine.dataset import evaluate
    chk = []
    for r in top.itertuples():
        p = {"reach": int(r.in_reach_mm), "z_stroke": int(r.in_z_stroke_mm), "twin_chuck": bool(r.in_twin_chuck), "pedestal_h": int(r.in_pedestal_mm),
             "lpm_layout": r.in_lpm_layout, "lp_height": int(r.in_lp_height_mm), "aligner_pos": r.in_aligner_pos,
             "profile": r.in_profile, "ffu_kg": 70, "robot_kg": 70, "robot_force": 100, "lpm_kg": 0}
        e = evaluate(p)
        chk.append({"eng_ok": e["out_ok"], "eng_rf_ok": e.get("out_rf_ok"), "eng_min_clear_mm": e["out_min_clear_mm"],
                    "eng_rf_dmax_mm": e.get("out_rf_dmax_mm"), "eng_efem_D_mm": e["out_efem_D_mm"], "eng_fail": e["fail_items"]})
    top = pd.concat([top, pd.DataFrame(chk)], axis=1)
    hit = int((top.eng_ok == 1).sum()); print(f"엔진 확인: 상위 {len(top)}개 중 {hit}개 실제 통과 · 최소 여유 오차 평균 {np.mean(np.abs(top.ai_out_min_clear_mm - top.eng_min_clear_mm)):.2f} mm")
  except ImportError as ex:
    print("엔진 확인 건너뜀 (engine 폴더가 노트북 옆에 없음):", ex)
top.to_csv(f"{OUT}/top10_ai_designs.csv", index=False, encoding="utf-8-sig")
fig, ax = plt.subplots(figsize=(7, 4.5))
s = cand.sample(min(20000, len(cand)), random_state=SEED)
sc = ax.scatter(s.in_reach_mm, s.ai_out_min_clear_mm, c=s.ai_p_out_ok, s=3, cmap="viridis", alpha=.5)
ax.scatter(top.in_reach_mm, top.ai_out_min_clear_mm, s=60, facecolors="none", edgecolors="red", lw=1.5, label=f"AI top {len(top)}")
ax.axhline(0, color="k", lw=.8); ax.set_xlabel("robot reach [mm]"); ax.set_ylabel("AI predicted min clearance [mm]")
plt.colorbar(sc, label="AI pass probability"); ax.legend(); ax.set_title(f"AI design search: {N_OPT:,} designs in {t_opt:.2f} s ({GPU})")
fig.tight_layout(); fig.savefig(f"{OUT}/optimization.png", dpi=150)
""")
md("""
## 6. 모델 저장 → 프로그램에 넣기
`efem_ai_model.json`을 프로그램 `EFEM_Configurator/models/`에 넣으면 ③ 단계 'AI 예측' 탭(보강 전/후 비교)과 ① 단계 '자동 추천'(AI 탐색)에서 쓰입니다.
""")
code("""
def layers(model):
    return [{"W": m.weight.detach().cpu().numpy().tolist(), "b": m.bias.detach().cpu().numpy().tolist()} for m in model if isinstance(m, nn.Linear)]
xx1 = torch.tensor(Xn[:1], dtype=torch.float32, device=DEV); t0 = time.time()
with torch.no_grad():
    for _ in range(200): reg(xx1)
t_pred = (time.time() - t0) / 200
num = lambda v: None if pd.isna(v) else round(float(v), 5)
model = {
    "info": {"source": "Elice GPU" if DEV.type == "cuda" else "CPU", "device": GPU, "date": datetime.datetime.now().strftime("%Y-%m-%d %H:%M"),
             "dataset": os.path.basename(DATA), "n_total": int(len(df)), "n_train": int(len(idx_fit)), "n_val": int(len(idx_val)), "n_test": int(len(idx_te)),
             "epochs": EPOCHS, "train_s": round(t_train, 1), "engine_s_per_case": round(float(df.t_total_s.mean()), 4), "ai_s_per_case": t_pred,
             "arch": f"MLP {'-'.join(map(str, BEST_HIDDEN))} ReLU, lr {BEST_LR:g} (PyTorch, 하이퍼파라미터 {len(GRID)}가지 중 최적)",
             "metrics": {r.target: {"r2": num(r.MLP_R2), "mae": num(r.MLP_MAE), "gbm_r2": num(r.GBM_R2)} for r in met.itertuples()},
             "cls_accuracy": {t: round(float(acc[t][0]), 4) for t in CLS},
             "optimization": {"n_designs": N_OPT, "seconds": round(t_opt, 3), "n_feasible": int(ok.sum()), "top_n": int(len(top)), "engine_confirmed": hit},
             "total_notebook_s": round(time.time() - T_START, 1)},
    "features": {"num": NUM, "cat": CAT}, "x_mean": x_mean.tolist(), "x_std": x_std.tolist(),
    "reg": {"targets": REG, "y_mean": y_mean.tolist(), "y_std": y_std.tolist(), "layers": layers(reg)},
    "cls": {"targets": CLS, "layers": layers(cls)},
    "search": {"ranges": RANGES, "free_cat": {"in_profile": ["30x30", "40x40"]}, "min_prob": MIN_PROB, "min_clear": MIN_CLEAR, "weights": {"reach": 0.4, "clear": 0.3, "rf_dmax": 0.3}},
}
with open(f"{OUT}/efem_ai_model.json", "w", encoding="utf-8") as fp:
    json.dump(model, fp, ensure_ascii=False)
print("저장:", f"{OUT}/efem_ai_model.json", round(os.path.getsize(f"{OUT}/efem_ai_model.json") / 1024), "KB")
print(f"엔진 1건 {model['info']['engine_s_per_case']} s vs AI 1건 {t_pred * 1000:.3f} ms · 노트북 전체 {time.time() - T_START:.0f} s")
""")
md("""
## 7. 보고서에 옮길 내용
- 데이터: 자동화 프로그램이 만든 `dataset.csv` (건수, 통과 비율은 2번 셀 출력)
- 하이퍼파라미터: `hparam_search.csv`, `hparam_r2.png` (6가지 설정 비교, 최적 설정 선택 근거)
- 성능: `metrics.csv` 보강 전/후 항목별 R²·MAE, 판정 정확도, GBM 비교 / `parity_before.png`, `parity_after.png`
- 최적화: `optimization.png`, `top10_ai_designs.csv` (AI 후보 → 엔진 확인 통과 수)
- 시간: 엔진 1건 vs AI 1건, 20만 건 탐색 시간 (6번 셀 출력)
""")
nb["cells"] = C
nb["metadata"]["kernelspec"] = {"name": "python3", "display_name": "Python 3"}
nbf.write(nb, os.path.join(HERE, "train_elice.ipynb"))
print("written")
