# TriFab EFEM Configurator — 엘리스 GPU AI 학습 (3조 TriFab)

**첨단AX 반도체장비 카티아설계·해석 AI 캠프 1차 프로젝트** 저장소 — 300 mm 2포트 **EFEM 설계 자동화 프로그램 + 엘리스 GPU 대리모델(AI) 학습**  
`반도체 장비 설계` · `EFEM · ATM 로봇 · LPM · FFU` · `Python 설계 자동화` · `3D 보 구조해석` · `자동 보강` · `엘리스 AI Cloud` · `PyTorch MLP` · `SEMI E63`

> "장비 조합(ATM 로봇 · 로드포트 · 얼라이너 · FFU)과 SEMI E63 치수를 입력하면, 역기구학 340자세 간섭 검증(0.1 mm 단위)과 3D 보 FEM 구조해석·자동 보강을 거친 EFEM 하우징 규격(가로 × 깊이 × 높이)을 산출하고, 엘리스 GPU에서 학습한 **MLP 대리모델**이 설계 20만 개를 0.21초에 탐색해 최적 후보를 엔진으로 재검증하는 설계 자동화" <br>
> ⚠️ 이 저장소에는 장비 **STEP 원본(약 440 MB)** 과 **실행 파일(`.exe`)** 이 **들어 있지 않습니다.** 그래서 STEP 생성 기능만 쓸 수 없고, 배치·검증 · 구조해석·자동 보강 · AI 예측 · 파트리스트 · 3D 화면은 그대로 동작합니다.
>
> 📂 **학습 데이터는 프로그램이 직접 만듭니다.** 외부 데이터 없이 이 프로그램의 엔진(배치 검증 + 3D 보 FEM)으로 계산한 설계 5,000건(`efem_elice/dataset.csv`)으로 학습합니다.
>
> | 구분 | 내용 |
> |---|---|
> | 입력 (설계 변수 12개) | 배치 7개: 리치 · Z 스트로크 · 트윈척 · 받침대 높이 · LPM 배치 · 로드포트 높이 · 얼라이너 / 구조 5개: FFU · 로봇 · 로봇 반력 · LPM 무게 · 프로파일 |
> | 출력 (결과 17개) | 보강 전 8개 (최소 여유 · 깊이 · 왕복 시간 · 변위 3 · 응력 · 고유진동수) · 자동 보강 후 6개 · 판정 3개 |
> | **AI 모델** | **MLP 대리모델** (Multi-Layer Perceptron, PyTorch) — 회귀 64-64 + 판정 128-128-64 · 대표 모델 7종 비교 후 선정 → [선정 근거](#-ai-모델--mlp-대리모델-이름--역할--선정-이유) |
>
> | 데이터 | 규모 |
> |---|---|
> | 엔진으로 계산한 설계 | 5,000건 (1.53 MB) |
> | 배치 검증 통과 / 보강 후 구조 통과 / 40×40 승급 필요 | 34.8 % / 85.5 % / 54.0 % |
> | 학습 · 검증 · 시험 | 3,500 · 500 · 1,000 |

---

## 🗺️ 전체 플로우 — 프로그램과 엘리스 GPU가 어떻게 연결되나요?

자동화 프로그램(내 PC) → 엘리스 GPU 학습 → 결과 활용까지 한 장으로 그린 파이프라인입니다.

[![TriFab EFEM AI 파이프라인](docs/pipeline.svg)](docs/pipeline.svg)

📊 **[엘리스 GPU 학습 결과 바로 보기 (그래프 · 정확도 표 · 실행된 노트북)](results/README.md)**

▶ [엘리스 학습·검증 흐름도 크게 보기](docs/elice_flow.svg) · [학습 결과값(노트북 1~6번) 보기](docs/elice_results.svg) · [엘리스 실행 과정 (화면 캡처)](docs/elice_guide.md)

---

## 🧠 AI 모델 — MLP 대리모델 (이름 · 역할 · 선정 이유)

| 항목 | 내용 |
|---|---|
| **모델명** | **MLP 대리모델** (Multi-Layer Perceptron Surrogate Model, PyTorch) |
| 구성 | 회귀 MLP **64-64** (ReLU) → 수치 14개 · 판정 MLP **128-128-64** → 통과 확률 3개 · 교차 확인용 **GBM** (scikit-learn HistGradientBoosting) |
| 하는 일 | 엔진(배치·간섭 검증 + 3D 보 FEM + 자동 보강)이 1건에 **0.86초** 걸리는 계산을 학습해 **0.12 ms**에 예측 → 설계 20만 개를 GPU로 한 번에 평가 |
| 쓰이는 곳 | 프로그램 ③ **AI 예측** 탭 (AI vs 엔진 비교) · **[AI로 최적 규격 찾기]** · 노트북 ⑤ 최적 설계 탐색 |
| 최종 판정 | AI는 후보를 좁히는 역할만 하고, 합격 판정과 수치는 항상 **엔진 재계산값** (상위 10개 10/10 통과) |

[![AI 모델 개요 — 입력 12개, 모델 구조, 출력 17개, 엔진 vs AI 예시](docs/model_overview.svg)](docs/model_overview.svg)

### 왜 MLP인가 — 대표 모델 7종을 같은 데이터로 비교

같은 `dataset.csv` 5,000건 · 같은 시험 1,000건 · 같은 입력 변환으로 측정했습니다 (`efem_elice/model_compare.py`, 결과 `efem_elice/compare_out/model_compare.csv`).

[![대표 모델 7종 비교 — 정확도, 최소 여유 오차, 판정 정확도, 20만 건 예측 시간, 프로그램 탑재](docs/model_compare.svg)](docs/model_compare.svg)

| 모델 | 수치 R² 평균 | 최소 여유 오차 | 배치 판정 | 20만 건 예측 | 모델 수 | 판단 |
|---|---|---|---|---|---|---|
| 선형 회귀 (Ridge) | 0.794 | 24.6 mm | 83.2 % | 0.03 s | 4 | 비선형(간섭·변위) 표현 못 함 |
| 다항 회귀 2차 | 0.918 | 13.3 mm | 96.7 % | 0.87 s | 4 | 최소 여유 오차 큼 |
| KNN | 0.779 | 11.0 mm | 90.6 % | 2.54 s | 2 | 정확도 낮음 · 학습 데이터 전체가 필요 |
| SVR | 0.927 | 10.2 mm | 95.5 % | 148 s | 17 | 느림 · 항목마다 모델 1개 |
| 랜덤 포레스트 | 0.880 | 23.1 mm | 97.8 % | 3.84 s | 2 | 최소 여유·왕복 시간 예측 약함 · 177 MB |
| **GBM** | **0.988** | **4.3 mm** | **99.0 %** | 6.75 s | 17 | 가장 정확 → **판정 교차 확인용으로 함께 사용** |
| **MLP (채택)** | **0.981** | **4.8 mm** | 96.0 % | **0.20 s** | **2** | 정확도 기준 통과 + 가장 빠름 + 프로그램 탑재 |

> 측정: 내 PC CPU 2코어, scikit-learn 기본 설정. 정확도 기준 = R² ≥ 0.95, 최소 여유 오차 ≤ 5 mm (노트북 탐색 기준 `MIN_CLEAR = 5`와 같음).

[![모델 선정 흐름 — 정밀도, 속도·동시 출력, 프로그램 탑재 조건으로 거르기](docs/model_selection.svg)](docs/model_selection.svg)

**선정 이유 4가지**

1. **정밀도** — R² 0.95 이상, 최소 여유 오차 5 mm 이하를 만족한 모델은 **GBM과 MLP 둘뿐**입니다. 선형·다항·KNN·SVR·랜덤 포레스트는 간섭 여유처럼 비선형이 강한 값의 오차가 10~25 mm라 후보 선별에 쓸 수 없습니다.
2. **출력 17개를 한 번에** — MLP는 출력층 크기만 늘리면 수치 14개를 **모델 1개**로 동시에 학습합니다 (판정 3개는 모델 1개 더). GBM은 항목마다 따로 만들어 **17개**가 필요합니다.
3. **대량 탐색 속도 (GPU를 쓰는 이유)** — 신경망 계산은 행렬 곱이라 GPU에서 병렬로 처리됩니다. 20만 건을 CPU에서도 0.20초, 엘리스 A100에서 0.21초(판정 · GBM 교차 확인 포함)에 평가합니다. GBM은 같은 일에 6.75초가 걸립니다.
4. **설계 프로그램 탑재** — 학습된 가중치 행렬 7개를 `efem_ai_model.json`으로 저장하면, 프로그램이 PyTorch 없이 **numpy 행렬 곱만으로** 같은 값을 계산합니다. 트리 모델은 트리 1,700개를 옮겨야 합니다.

**GBM을 같이 쓰는 이유** — 배치 판정 정확도는 GBM(99.0 %)이 MLP(96.0 %)보다 높습니다. 그래서 최적 설계 탐색에서는 **MLP와 GBM이 모두 통과 확률 0.9 이상**으로 본 설계만 후보로 남깁니다. 합격 경계 근처(예: 최소 여유 1.1 mm)는 AI 확률이 낮게 나올 수 있어, 최종 판정은 항상 엔진이 합니다.

**모델 크기를 정한 근거** — 은닉층 3종(64-64 · 128-128-64 · 256-256-128) × 학습률 2종 = 6가지를 학습해 검증 R²가 가장 높은 **64-64 · lr 0.003**(평균 0.9749)을 골랐습니다. 데이터가 5,000건이라 큰 모델은 오히려 검증 정확도가 낮았습니다(256-256-128: 0.9641). → [자세한 비교 (docs/model_selection.md)](docs/model_selection.md)

---

## 🎯 최종 결과물 미리보기 — 무엇이 만들어지나요?

```text
장비 규격 ──▶ 배치·간섭 검증 ──▶ 구조해석·자동 보강 ──▶ 데이터셋 5,000건 ──▶ 엘리스 GPU 학습 ──▶ AI 최적 설계 + EFEM 규격
(ATM·LPM·FFU)  (역기구학 340자세)   (3D 보 FEM · 보강 8종)   (dataset.csv)        (A100 · MLP)        (W × D × H 추천)
```

| # | 주제 | 결과물 | 관련 파일 |
|---|---|---|---|
| ① | EFEM 배치·간섭 자동 검증 | 리치 · Z 범위 · 동작 경로 간섭을 340자세로 확인, EFEM 깊이 자동 산출 | `program/engine/layout.py` |
| ② | 프레임 구조해석 · 자동 보강 | FFU · 로봇 변위, 응력, 고유진동수 계산 → 기준 미달 시 보강안 자동 추가 | `program/engine/frame_fem.py` |
| ③ | 엘리스 GPU AI 학습 | **MLP 대리모델**: 하이퍼파라미터 6가지 비교 → 학습 → GBM과 비교 → 20만 개 설계 탐색 | `efem_elice/train_elice.ipynb` · `efem_elice/model_compare.py` |
| ④ | AI 예측 탭 · EFEM 규격 추천 | 프로그램에서 AI 예측 vs 엔진 비교, 30×30 / 40×40 추천 규격 | `program/engine/ai_model.py` · `efem_elice/cells/recommend_WxDxH.py` |

### ① 배치·간섭 검증 + ② 구조해석·자동 보강 — `EFEM Configurator` 화면

`run_configurator.bat`을 실행하고 설계 변수(리치 · Z 스트로크 · 트윈척 · 받침대 · LPM 배치 · 로드포트 높이)를 바꾸면,
3D 화면과 검증 결과가 바로 바뀝니다. **[② 구조해석·자동 보강]** 에서 프레임을 계산하고 기준(FFU 변위 ≤ 1 mm · 로봇 변위 ≤ 0.1 mm · 응력 ≤ 70 MPa · 1차 ≥ 10 Hz)을 못 넘으면 보강안을 무게 대비 효과 순으로 추가합니다.

<img src="docs/images/31.png" alt="EFEM Configurator v1.4.5 화면과 AI 예측 탭" width="900">

### ③ 엘리스 GPU 학습 — `train_elice.ipynb` (Cell → Run All, 약 5분)

모델: **MLP 대리모델** (회귀 64-64 + 판정 128-128-64, PyTorch) · `cuda · NVIDIA A100 80GB PCIe MIG 3g.40gb · torch 2.14.1` 에서 실행했습니다.

| 단계 | 결과 |
|---|---|
| 하이퍼파라미터 비교 (은닉층 3 × 학습률 2 = 6가지) | 최적 **64-64 · lr 0.003** (검증 R² 평균 0.9749) |
| 최종 학습 | **54.5초** (GPU) · 노트북 전체 279초 |
| 수치 예측 정확도 (14개 항목) | R² **0.9186 ~ 0.9996** |
| 판정 정확도 (배치 통과 · 보강 후 통과 · 40×40 승급) | MLP **94.5 ~ 98.9 %** · 비교 모델 GBM 99.0 ~ 99.6 % |
| AI 최적 설계 탐색 | **200,000건 0.21초** → 조건 만족 1,443건 → 상위 10개 |
| 엔진으로 최종 확인 | **10개 중 10개 통과** · 최소 여유 예측 오차 평균 3.97 mm |
| 계산 속도 | 엔진 1건 0.8562초 vs AI 1건 0.118 ms → **약 7,000배** |

<img src="docs/images/22.png" alt="하이퍼파라미터 6가지 비교 결과" width="900">

<img src="docs/images/25.png" alt="AI 최적 설계 탐색 상위 10개" width="900">

### ④ AI 예측 탭 · 추천 EFEM 규격

`elice_out/efem_ai_model.json` 을 `program/models/` 에 넣으면 ③단계 **AI 예측** 탭에 학습 정보와 **AI 예측 vs 엔진** 비교가 나옵니다.
노트북의 추천 셀(`efem_elice/cells/recommend_WxDxH.py`)은 30×30 · 40×40 프로파일별로 1개씩 고르고, 근거 있는 여유로 EFEM 규격을 다시 계산합니다.

| 구분 | 추천 규격 (가로 × 깊이 × 높이) | 구조 재계산 |
|---|---|---|
| **프로그램 [AI로 최적 규격 찾기]** (엘리스 GPU 모델, 40×40) | **1300 × 910 × 1710 mm** (바닥부터 1831 mm) | 기준 통과 · FFU 0.336 mm · 1차 12.73 Hz · 응력 6.9 MPa · 61.9 kg · 보강 5개 |
| 추천 셀 시험 실행 (내 PC) 40×40 | **1340 × 900 × 1710 mm** (바닥부터 1831 mm) | 기준 통과 · FFU 0.37 mm · 1차 12.8 Hz · 62.6 kg |
| 추천 셀 시험 실행 (내 PC) 30×30 | 1340 × 900 × 1700 mm | 기준 미달 (FFU 1.12 mm · 1차 9.39 Hz) → 단면 상향 필요 |

| 여유 | 값 | 근거 |
|---|---|---|
| 로봇 선회 반경 · 최고점 ↔ 벽 · FFU | 30 mm | Kawasaki 특허 USRE45772E1 (로봇 링크–뒷벽 간격 30 mm) |
| 그 밖의 장비 ↔ 벽 · 가로재 | 10 mm | 공차 누적 약 5 mm × 안전율 2 |
| 로드포트 1대 정면 폭 | 505 mm | SEMI E63 (BOLTS) |
| 로드포트 장착면 높이 | 바닥~1386 mm | SEMI E63 (BOLTS) |
| 비교 (상용 2포트 EFEM) | — | Hirata 정면 폭 1290 mm · Hine DLP-300 1377 × 760 × 2034.5 mm |

<p align="center">
<img src="docs/images/33.png" alt="AI 예측 탭 - EFEM 최적 규격 1300 × 910 × 1710 mm" width="49%" align="middle">
<img src="docs/images/32.png" alt="AI 예측 탭 - 보강 추천 (보강 순서와 보강 전후 효과)" width="49%" align="middle">
</p>

---

## ✅ 결론 — 왜 이 프로그램을 쓰고, 어디에 쓰나요?

**왜 쓰나요?** EFEM 하우징 크기는 안에 들어가는 장비(ATM 로봇 · 로드포트 2대 · 얼라이너 · FFU)가 서로, 그리고 벽과 부딪히지 않으면서 프레임이 하중을 버티는 **가장 작은 크기**로 정해야 합니다. 보통은 CATIA 배치 → 간섭 확인 → MIDAS NFX 해석 → 보강 → 크기 수정을 손으로 되풀이하는데, 이 프로그램은 그 과정을 한 번에 처리합니다.

| 이유 | 내용 |
|---|---|
| 한 화면, 한 번의 검토 | 장비 규격과 설계 변수를 넣으면 배치·간섭 검증(0.1 mm 단위) → 3D 보 FEM 구조해석 → 자동 보강 → EFEM 규격 산출까지 한 화면에서 한 번에 검토합니다. |
| AI로 빠른 탐색 | **MLP 대리모델**이 엔진 1건 0.86초 계산을 0.12 ms로 예측해(약 7,000배) 설계 20만 개를 탐색하고, 상위 후보만 엔진으로 재검증합니다. |
| 근거 있는 크기 | 여유는 Kawasaki 특허(30 mm) · SEMI E63(로드포트 505 mm, 장착면 1386 mm) · 공차 누적(10 mm) 근거로 정하고, 결과는 상용 EFEM(Hirata · Hine)과 비교할 수 있습니다. |
| 믿을 수 있는 결과 | AI는 후보를 추리는 역할만 하고 최종 판정은 항상 엔진 계산으로 확인합니다 (추천 상위 10개 엔진 통과 10/10). |
| 다음 작업으로 연결 | STEP(CATIA) · 파트리스트(BOM) · MIDAS NFX 입력 파일로 바로 내보내 상세 설계와 해석을 이어 갑니다. |

**어디에 쓰나요?**

- **새 EFEM 개념 설계** — 장비 조합과 SEMI E63 치수를 기준으로, 로봇 동작 340자세 간섭 여유(0.1 mm 단위)와 프레임 변위·응력·고유진동수 기준을 모두 만족하는 하우징 규격(가로 × 깊이 × 높이)과 프레임 단면을 개념설계 단계에서 정량적으로 확정합니다.
- **장비가 바뀔 때 영향 검토** — 로봇 리치 · Z 스트로크, 로드포트 배치, 받침대 · 로드포트 높이를 바꾸면 간섭 · 크기 · 보강이 어떻게 달라지는지 바로 확인합니다.
- **프레임 보강 검토** — 상세 해석 전에 보강이 필요한지, 무엇을 어떤 순서로 넣을지 초안을 얻고 3D로 확인합니다.
- **견적 · 협의 자료** — 추천 규격과 파트리스트(BOM)로 크기 · 무게 · 부품 수량을 빠르게 공유합니다.
- **다른 장비로 확장** — 장비 규격을 바꿔 데이터셋을 다시 만들고 엘리스 GPU에서 재학습하면, 같은 방식으로 다른 하우징에도 쓸 수 있습니다.


## 0. 준비물 (설치로 해결되지 않는 것)

| 준비물 | 어디서 |
|---|---|
| Windows PC + **Python 3.12** | 강의장 PC |
| **엘리스 AI Cloud** 계정 · GPU 인스턴스 (A100 MIG 3g.40gb) | 내 기관 → 이젠아카데미 (ezen.elice.io) → AI Cloud |
| 장비 STEP 원본 (STEP 생성 기능을 쓸 때만) | 팀 공유 드라이브 → `program/assets/step/` 에 넣기 |

## 1. 내 PC 설치 · 실행 (약 5분)

1. **Python 3.12** 설치 — 설치 첫 화면에서 **`Add python.exe to PATH` 반드시 체크**
2. 이 저장소를 내려받고 (`Code → Download ZIP` 또는 `git clone`) 압축을 풉니다. 경로는 `C:\EFEM` 처럼 짧게.
3. `program\run_configurator.bat` 더블클릭 — 처음 한 번 `.venv` 를 만들고 필요한 라이브러리를 설치합니다.

```bat
cd C:\EFEM\program
run_configurator.bat
```

✅ 브라우저에 `http://127.0.0.1:8765` 가 열리고 오른쪽 위에 **Python 엔진 연결됨** 이 보이면 성공.

## 2. 학습 데이터 만들기 (선택)

저장소에 `efem_elice/dataset.csv` (5,000건)가 이미 들어 있어 이 단계는 건너뛰어도 됩니다.
새로 만들려면 프로그램 **③ 출력·AI·기록 → AI 학습 데이터셋** 에서 건수를 넣고 **[데이터셋 만들기]** → **[dataset.csv 다운로드]**.

## 3. 엘리스 GPU 준비 (Jupyter)

1. `efem_elice` 폴더를 오른쪽 클릭 → **보내기 → 압축(ZIP) 폴더**로 `efem_elice.zip` 을 만듭니다.
2. 엘리스 인스턴스 **[연결] → [웹 실행 환경 사용]** → Jupyter **Upload** 로 `efem_elice.zip` 업로드
3. **New → Terminal** 에서 압축 풀기

```bash
python -m zipfile -e efem_elice.zip .
```

✅ Files 탭에 `efem_elice/` 폴더(train_elice.ipynb · dataset.csv · engine · assets)가 보이면 성공.

## 4. 학습 실행

`efem_elice/train_elice.ipynb` 를 열고 **Cell → Run All**.
첫 셀이 라이브러리를 설치합니다 (`%pip install -q numpy torch pandas scikit-learn matplotlib`).

✅ 첫 셀 끝에 `장치: cuda NVIDIA A100 80GB PCIe MIG 3g.40gb` 가 나오면 GPU로 학습 중입니다.

## 5. 결과 가져오기 → 프로그램에 넣기

터미널에서 **한 줄씩** 입력합니다.

```bash
cd ~/efem_elice
python -m zipfile -c elice_result.zip elice_out train_elice.ipynb
```

Files 탭에서 `elice_result.zip` 의 **체크박스**를 선택하고 **Download** (이름을 클릭하면 편집기로 열립니다).
압축을 풀어 `elice_out\efem_ai_model.json` 을 `program\models\` 에 복사하고 프로그램을 다시 켭니다.

### ✅ 합격 기준

- 노트북 6번 셀에 `저장: elice_out/efem_ai_model.json`
- 5번 셀에 `엔진 확인: 10개 중 10개 통과`
- 프로그램 ③단계 **AI 예측** 탭의 학습 정보가 `Elice GPU · NVIDIA A100 …` 이고 학습 날짜가 방금 시간 (UTC 기준, 한국 시간 −9시간)

---

## 폴더 구조

```text
TriFab-EFEM-AI\
├─ program\              자동화 프로그램 (EFEM Configurator v1.4.5, 12/18 설계 기준 반영)
│  ├─ app.py · launcher.py · run_configurator.bat · requirements.txt
│  ├─ engine\            layout(배치·검증) · frame_fem(구조해석·보강) · dataset · ai_model
│  ├─ web\               화면 (app.js · femview.js 등 직접 작성 + lib\ = three.js 3D 라이브러리)
│  ├─ assets\step\       ← 장비 STEP 원본을 여기에 (저장소에는 없음)
│  └─ models\            efem_ai_model.json (엘리스 GPU 학습 모델, 들어 있음)
├─ efem_elice\           엘리스에 올리는 학습 패키지 (efem_elice.zip 내용)
│  ├─ model_compare.py · compare_out\   AI 모델 7종 비교 (모델 선정 근거)
│  ├─ train_elice.ipynb · dataset.csv · engine\ · assets\
│  └─ cells\recommend_WxDxH.py   30×30 / 40×40 추천 + EFEM 규격(W × D × H) 셀
├─ results\              엘리스 결과 (실행된 노트북 · elice_out\ 모델 · 표 · 그래프) → results\README.md
├─ patches\              12/18 기준 패치 (벽–ATM 5 mm · 내부 깊이 790 · 얼라이너 척 로봇 쪽)
└─ docs\                 파이프라인 · 흐름도 · 결과값 SVG · AI 모델 개요·비교·선정 SVG · 엘리스 실행 과정 · GPU 가이드
```

### 언어 구성 — Python 프로그램인데 JavaScript가 많은 이유

계산(배치 검증 · 구조해석 · 자동 보강 · AI 예측)은 모두 **Python**(`program/engine/`)입니다. 화면은 Python이 띄운 로컬 서버(`app.py`)에 브라우저가 접속해 그리는 웹 화면이라 JavaScript로 되어 있고, 3D 표시에 쓰는 오픈소스 라이브러리 **three.js**(`program/web/lib/`, 약 2.3 MB)를 그대로 넣어 두었습니다. GitHub 언어 막대는 파일 크기로 세기 때문에 이 라이브러리 때문에 JavaScript가 많아 보입니다. 직접 작성한 JavaScript는 화면 코드 약 160 KB, Python은 약 550 KB입니다.

## 설계 기준 (12/18)

| 항목 | 값 |
|---|---|
| EFEM 내부 깊이 | 790 mm (바깥 850 = 790 + 프로파일 30 × 2) |
| 벽–ATM 로봇 최소 여유 | 5 mm (선회 반경 기준) |
| 얼라이너 | 척(웨이퍼 쪽)을 로봇 쪽으로 회전 |
| 구조 기준 | FFU 변위 ≤ 1 mm · 로봇 장착부 변위 ≤ 0.1 mm · 응력 ≤ 70 MPa · 1차 고유진동수 ≥ 10 Hz |

## 막혔을 때

| 증상 | 확인 |
|---|---|
| `ModuleNotFoundError: No module named 'numpy'` | 첫 셀이 `%pip install -q numpy torch pandas scikit-learn matplotlib` 인지 (`!pip` 가 아니라 `%pip`) |
| `bash: elice_out: command not found` | `python -m zipfile -c elice_result.zip elice_out train_elice.ipynb` 를 **한 줄로** 입력했는지 |
| `elice_result.zip is not UTF-8 encoded` | zip 이름을 클릭하지 말고 체크박스 선택 → Download |
| `Delete Failed: A directory must be empty` | 결과를 받은 뒤 터미널에서 `rm -rf ~/efem_elice` |
| 노트북 실행 중 `FileNotFoundError` | 노트북을 연 채로 폴더를 지웠는지 → 노트북을 닫고 다시 열어 Kernel → Restart & Run All |
| AI 예측 탭에 **모델 없음** | `program\models\` 에 `efem_ai_model.json` 이 있는지, 프로그램을 다시 켰는지 |
| STEP 생성 시 `STEP 원본이 없습니다` | `program\assets\step\` 에 STEP 원본을 넣었는지 |
| 윈도우 압축 풀기 실패 (ZIP 폴더가 올바르지 않음) | 다운로드가 끝났는지 · 반디집/7-Zip으로 풀기 · `C:\EFEM` 같은 짧은 경로에서 풀기 |

