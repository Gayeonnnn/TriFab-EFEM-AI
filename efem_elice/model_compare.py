# -*- coding: utf-8 -*-
"""AI 모델 선정 근거 — 대표 모델 7종을 같은 데이터·같은 분할로 비교

train_elice.ipynb 와 같은 dataset.csv, 같은 입력 변환(featurize), 같은 학습/시험 분할(SEED 2026)을 씁니다.
비교 항목: 수치 예측 정확도(R², 14개 항목 · 최소 여유 R²·평균 오차 mm) · 판정 정확도(배치 통과) · 학습 시간 · 20만 건 예측 시간 ·
           필요한 모델 개수 · 저장 크기 · 프로그램(numpy)에 바로 넣을 수 있는지

실행:  python model_compare.py            (CPU, 약 5~10분)
결과:  compare_out/model_compare.csv
"""
import json, os, pickle, time, warnings
import numpy as np, pandas as pd
import torch, torch.nn as nn
from sklearn.model_selection import train_test_split
from sklearn.metrics import r2_score, accuracy_score, mean_absolute_error
from sklearn.linear_model import Ridge, LogisticRegression
from sklearn.preprocessing import PolynomialFeatures
from sklearn.pipeline import make_pipeline
from sklearn.neighbors import KNeighborsRegressor, KNeighborsClassifier
from sklearn.ensemble import RandomForestRegressor, RandomForestClassifier, HistGradientBoostingRegressor, HistGradientBoostingClassifier
from sklearn.svm import SVR, SVC
from sklearn.multioutput import MultiOutputRegressor

warnings.filterwarnings("ignore")
SEED, N_OPT = 2026, 200_000
HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "compare_out"); os.makedirs(OUT, exist_ok=True)
torch.manual_seed(SEED); np.random.seed(SEED); torch.set_num_threads(os.cpu_count() or 1)

# ---- train_elice.ipynb 2번 셀과 동일
df = pd.read_csv(os.path.join(HERE, "dataset.csv"), encoding="utf-8-sig")
NUM = ["in_reach_mm", "in_z_stroke_mm", "in_twin_chuck", "in_pedestal_mm", "in_lp_height_mm",
       "in_ffu_kg", "in_robot_kg", "in_robot_force_n", "in_lpm_kg"]
CAT = {"in_lpm_layout": ["left", "right", "split"], "in_aligner_pos": ["auto", "left", "right"], "in_profile": ["30x30", "40x40"]}
REG = ["out_min_clear_mm", "out_efem_D_mm", "out_t_cycle_s", "out_fem_dmax_mm", "out_fem_d_ffu_mm", "out_fem_d_robot_mm",
       "out_fem_smax_mpa", "out_fem_f1_hz", "out_rf_n", "out_rf_dmax_mm", "out_rf_d_ffu_mm", "out_rf_d_robot_mm",
       "out_rf_smax_mpa", "out_rf_f1_hz", "out_rf_frame_kg"]
CLS = ["out_ok", "out_rf_ok", "out_rf_upgrade"]
df = df.dropna(subset=NUM + list(CAT) + REG + CLS).reset_index(drop=True)
REG = [t for t in REG if df[t].nunique() > 1]


def featurize(d):
    x = [d[c].astype(float).values[:, None] for c in NUM]
    for c, vals in CAT.items():
        x += [(d[c].astype(str) == v).astype(float).values[:, None] for v in vals]
    return np.hstack(x)


X = featurize(df); Y = df[REG].values.astype(float); yc = df["out_ok"].values.astype(int)
idx = np.arange(len(df))
tr, te = train_test_split(idx, test_size=0.2, random_state=SEED, stratify=yc)
fit, val = train_test_split(tr, test_size=0.125, random_state=SEED, stratify=yc[tr])
xm, xs = X[tr].mean(0), X[tr].std(0) + 1e-9; ym, ys = Y[tr].mean(0), Y[tr].std(0) + 1e-9
Xn = (X - xm) / xs; Yn = (Y - ym) / ys
Xopt = Xn[np.random.default_rng(SEED).integers(0, len(Xn), N_OPT)]      # 20만 건 예측 시간 측정용


def r2_all(P):
    T = Y[te]
    return [r2_score(T[:, j], P[:, j]) for j in range(len(REG)) if np.std(T[:, j]) > 1e-12]


def size_kb(obj):
    return len(pickle.dumps(obj)) / 1024


class TorchMLP:
    """train_elice.ipynb 와 같은 MLP (64-64 ReLU, AdamW lr 0.003, 600 epoch, 검증 손실 최소 시점 저장)"""
    def __init__(self, n_out, hidden=(64, 64), lr=3e-3, epochs=600, cls=False):
        L, d = [], X.shape[1]
        for h in hidden:
            L += [nn.Linear(d, h), nn.ReLU()]; d = h
        self.m = nn.Sequential(*L, nn.Linear(d, n_out)); self.lr, self.ep, self.cls = lr, epochs, cls

    def fit(self, x, y, xv, yv):
        lf = nn.BCEWithLogitsLoss() if self.cls else nn.MSELoss()
        xt, yt = torch.tensor(x, dtype=torch.float32), torch.tensor(y, dtype=torch.float32)
        xv, yv = torch.tensor(xv, dtype=torch.float32), torch.tensor(yv, dtype=torch.float32)
        opt = torch.optim.AdamW(self.m.parameters(), lr=self.lr, weight_decay=1e-4)
        sch = torch.optim.lr_scheduler.CosineAnnealingLR(opt, self.ep); best = (1e9, None)
        for _ in range(self.ep):
            self.m.train(); perm = torch.randperm(len(xt))
            for i in range(0, len(xt), 256):
                b = perm[i:i + 256]; opt.zero_grad(); lf(self.m(xt[b]), yt[b]).backward(); opt.step()
            sch.step(); self.m.eval()
            with torch.no_grad():
                lv = lf(self.m(xv), yv).item()
            if lv < best[0]:
                best = (lv, {k: v.clone() for k, v in self.m.state_dict().items()})
        self.m.load_state_dict(best[1]); return self

    def predict(self, x):
        with torch.no_grad():
            return self.m(torch.tensor(x, dtype=torch.float32)).numpy()


# 이름, 회귀 모델, 분류 모델, 필요한 모델 수(수치 14개 + 판정 3개를 맡는 모델 개수), numpy만으로 프로그램 탑재 가능 여부
MODELS = [
    ("선형 회귀 (Ridge)", lambda: Ridge(1e-3), lambda: LogisticRegression(max_iter=2000), 1 + 3, "가능 (행렬 1개)"),
    ("다항 회귀 2차 (Polynomial)", lambda: make_pipeline(PolynomialFeatures(2), Ridge(1e-3)),
     lambda: make_pipeline(PolynomialFeatures(2), LogisticRegression(max_iter=3000)), 1 + 3, "가능 (행렬 1개)"),
    ("K-최근접 이웃 (KNN)", lambda: KNeighborsRegressor(5, weights="distance"), lambda: KNeighborsClassifier(5), 2,
     "어려움 (학습 데이터 전체를 들고 다님)"),
    ("서포트 벡터 회귀 (SVR)", lambda: MultiOutputRegressor(SVR(C=10, epsilon=0.01), n_jobs=-1), lambda: SVC(C=10), 14 + 3,
     "어려움 (항목마다 모델 1개)"),
    ("랜덤 포레스트 (RF)", lambda: RandomForestRegressor(200, n_jobs=-1, random_state=SEED),
     lambda: RandomForestClassifier(200, n_jobs=-1, random_state=SEED), 2, "어려움 (트리 200개 × 깊이 수십)"),
    ("그래디언트 부스팅 (GBM)", lambda: MultiOutputRegressor(HistGradientBoostingRegressor(random_state=SEED)),
     lambda: HistGradientBoostingClassifier(random_state=SEED), 14 + 3, "어려움 (항목마다 트리 100개)"),
    ("다층 퍼셉트론 (MLP) ← 채택", None, None, 2, "가능 (가중치 행렬 3+4개 → efem_ai_model.json)"),
]

rows = []
for name, mk_r, mk_c, n_models, deploy in MODELS:
    print("▶", name, flush=True)
    t0 = time.time()
    if mk_r is None:
        torch.manual_seed(SEED); reg = TorchMLP(len(REG)).fit(Xn[fit], Yn[fit], Xn[val], Yn[val])
        torch.manual_seed(SEED); cls = TorchMLP(1, (128, 128, 64), 2e-3, cls=True).fit(Xn[fit], yc[fit, None], Xn[val], yc[val, None])
        t_fit = time.time() - t0
        P = reg.predict(Xn[te]) * ys + ym; acc = accuracy_score(yc[te], cls.predict(Xn[te])[:, 0] > 0)
        t1 = time.time(); reg.predict(Xopt); cls.predict(Xopt); t_opt = time.time() - t1
        kb = size_kb([p.detach().numpy() for p in list(reg.m.parameters()) + list(cls.m.parameters())])
    else:
        reg = mk_r().fit(Xn[tr], Yn[tr]); cls = mk_c().fit(Xn[tr], yc[tr]); t_fit = time.time() - t0
        P = reg.predict(Xn[te]) * ys + ym; acc = accuracy_score(yc[te], cls.predict(Xn[te]))
        t1 = time.time(); reg.predict(Xopt); cls.predict(Xopt); t_opt = time.time() - t1
        kb = size_kb((reg, cls))
    r2 = r2_all(P); jc = REG.index("out_min_clear_mm")
    rows.append({"model": name, "R2_mean": np.mean(r2), "R2_min": np.min(r2),
                 "R2_min_clear": r2_score(Y[te, jc], P[:, jc]), "MAE_min_clear_mm": mean_absolute_error(Y[te, jc], P[:, jc]),
                 "acc_out_ok": acc,
                 "train_s": t_fit, "predict_200k_s": t_opt, "n_models": n_models, "size_kb": kb, "program_numpy": deploy})
    print({k: (round(v, 4) if isinstance(v, float) else v) for k, v in rows[-1].items()}, flush=True)

res = pd.DataFrame(rows)
res.to_csv(os.path.join(OUT, "model_compare.csv"), index=False, encoding="utf-8-sig")
print(res.round(4).to_string())
