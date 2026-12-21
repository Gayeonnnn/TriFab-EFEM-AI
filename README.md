# TriFab EFEM Configurator — 엘리스 GPU AI 학습 (3조 TriFab)

**첨단AX 반도체장비 카티아설계·해석 AI 캠프 1차 프로젝트** 저장소 — 300 mm 2포트 **EFEM 설계 자동화 프로그램 + 엘리스 GPU 대리모델(AI) 학습**  
`반도체 장비 설계` · `EFEM · ATM 로봇 · LPM · FFU` · `Python 설계 자동화` · `3D 보 구조해석` · `자동 보강` · `엘리스 AI Cloud` · `PyTorch MLP` · `SEMI E63`

> "장비 규격을 넣으면 배치·간섭을 검증하고, 프레임을 구조해석·보강한 뒤, GPU에서 학습한 AI가 20만 개 설계를 0.2초에 훑어 EFEM 규격(가로 × 깊이 × 높이)을 추천하는 자동화" <br>
> ⚠️ 이 저장소에는 장비 **STEP 원본(약 440 MB)** 과 **실행 파일(`.exe`)** 이 **들어 있지 않습니다.** 그래서 STEP 생성 기능만 쓸 수 없고, 배치·검증 · 구조해석·자동 보강 · AI 예측 · 파트리스트 · 3D 화면은 그대로 동작합니다.
>
> 📂 **학습 데이터는 프로그램이 직접 만듭니다.** 외부 데이터 없이 이 프로그램의 엔진(배치 검증 + 3D 보 FEM)으로 계산한 설계 5,000건(`efem_elice/dataset.csv`)으로 학습합니다.
>
> | 구분 | 내용 |
> |---|---|
> | 입력 (설계 변수 12개) | 배치 7개: 리치 · Z 스트로크 · 트윈척 · 받침대 높이 · LPM 배치 · 로드포트 높이 · 얼라이너 / 구조 5개: FFU · 로봇 · 로봇 반력 · LPM 무게 · 프로파일 |
> | 출력 (결과 17개) | 보강 전 8개 (최소 여유 · 깊이 · 왕복 시간 · 변위 3 · 응력 · 고유진동수) · 자동 보강 후 7개 · 판정 3개 |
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

▶ [엘리스 학습·검증 흐름도 크게 보기](docs/elice_flow.svg) · [학습 결과값(노트북 1~6번) 보기](docs/elice_results.svg) · [엘리스 실행 과정 (화면 캡처)](docs/elice_guide.md)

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
| ③ | 엘리스 GPU AI 학습 | 하이퍼파라미터 6가지 비교 → MLP 학습 → GBM과 비교 → 20만 개 설계 탐색 | `efem_elice/train_elice.ipynb` |
| ④ | AI 예측 탭 · EFEM 규격 추천 | 프로그램에서 AI 예측 vs 엔진 비교, 30×30 / 40×40 추천 규격 | `program/engine/ai_model.py` · `efem_elice/cells/recommend_WxDxH.py` |

### ① 배치·간섭 검증 + ② 구조해석·자동 보강 — `EFEM Configurator` 화면

`run_configurator.bat`을 실행하고 설계 변수(리치 · Z 스트로크 · 트윈척 · 받침대 · LPM 배치 · 로드포트 높이)를 바꾸면,
3D 화면과 검증 결과가 바로 바뀝니다. **[② 구조해석·자동 보강]** 에서 프레임을 계산하고 기준(FFU 변위 ≤ 1 mm · 로봇 변위 ≤ 0.1 mm · 응력 ≤ 70 MPa · 1차 ≥ 10 Hz)을 못 넘으면 보강안을 무게 대비 효과 순으로 추가합니다.

<img src="docs/images/31.png" alt="EFEM Configurator v1.4.5 화면과 AI 예측 탭" width="900">

### ③ 엘리스 GPU 학습 — `train_elice.ipynb` (Cell → Run All, 약 5분)

`cuda · NVIDIA A100 80GB PCIe MIG 3g.40gb · torch 2.14.1` 에서 실행했습니다.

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

### ④ AI 예측 탭 · 추천 EFEM 규격 — 장비 규격을 알고 EFEM 크기를 추천

#### 왜 이 프로그램이 필요한가요?

EFEM 하우징은 **안에 들어가는 장비(ATM 로봇 · 로드포트 2대 · 얼라이너 · FFU)가 서로, 그리고 벽과 부딪히지 않으면서 프레임이 FFU · 로봇 하중을 버티는 가장 작은 상자**여야 합니다.
크기를 줄이면 간섭이 생기고, 키우면 무게와 바닥 면적이 늘어납니다. 그래서 보통은 아래 과정을 손으로 여러 번 되풀이합니다.

| 단계 | 기존 방식 (손으로 반복) | 이 프로그램 |
|---|---|---|
| 장비 배치 · 간섭 확인 | CATIA에 장비를 놓고 로봇 자세를 바꿔 가며 눈으로 확인 | 로봇 340자세를 자동 계산, 간섭·여유를 mm로 표시 |
| 프레임 구조 확인 | MIDAS NFX 모델을 따로 만들어 해석 | 3D 보 FEM으로 변위 · 응력 · 고유진동수 즉시 계산 |
| 보강 | 결과를 보고 사람이 보강 위치를 정해 다시 해석 | 기준 미달이면 보강 8종 중 효과 큰 순서로 자동 추가 |
| 하우징 크기 | 위 과정을 크기마다 반복 | **AI가 설계 20만 개를 약 1초에 평가 → 엔진 확인 → 가로 × 깊이 × 높이 추천** |

#### AI가 알고 있는 장비 규격

AI는 아래 장비 규격으로 엔진(배치 검증 + 구조해석)이 계산한 설계 5,000건을 엘리스 GPU에서 학습했습니다. 그래서 설계 변수만 넣으면 **이 장비들이 들어갔을 때** 간섭 여유, 프레임 변위, 보강 필요 여부를 바로 예측합니다.

<img src="docs/images/35.png" alt="EFEM 안에 들어가는 장비: FFU 1175×650, ATM 로봇, 로드포트 LPM1·LPM2, 얼라이너와 치수 표시" width="900">

| 장비 | 규격 | EFEM 크기에 미치는 영향 |
|---|---|---|
| ATM 로봇 (SCARA 2링크 + 트윈 핸드) | 링크 292.5 + 301.4 mm · 리치 800~1100 mm (기본 1050) · Z 스트로크 250~600 mm (기본 350) · 70 kg · 동작 반력 100 N | 선회 반경 → **깊이 · 가로**, 로봇 최고점 → **높이**, 무게 → 프레임 변위 |
| 로드포트 RV201F07N × 2 | 폭 500 mm · 1대당 정면 폭 505 mm · 높이 1366.5 mm (SEMI E63) | 정면 **가로**, 장착면 높이 → FFU 받침 높이 |
| FFU EP01-FFU-000 | 1175 × 650 × 363.5 mm · 70 kg | 상부 **가로 · 깊이**, **높이**, 프레임 상부 하중 |
| 웨이퍼 얼라이너 | 본체 220 × 308 mm (임시값) · 300 mm 웨이퍼 | **가로** (웨이퍼 반지름 150 mm가 벽에 닿지 않게) |

#### 어떻게 추천하나요? — 버튼 하나, 약 30초

`AI 예측` 탭의 **[AI로 최적 규격 찾기]** 를 누르면:

1. **AI 탐색** — 설계 200,000개를 AI가 약 1초에 평가해 배치·구조 통과 확률이 높고 여유가 충분한 후보만 남깁니다.
2. **엔진 확인** — 후보 5개를 엔진으로 다시 계산(배치 검증 + 구조해석 + 자동 보강)해 가장 가볍고 단단한 설계를 고릅니다. AI가 30×30 프레임은 40×40 승급이 필요하다고 판단하면 30×30 계산은 건너뜁니다.
3. **규격 계산** — 고른 설계의 장비를 아래 **근거 있는 여유**로 감싸는 가장 작은 가로 × 깊이 × 높이를 구하고, 그 크기로 구조해석을 한 번 더 합니다.

| 결과 (엘리스 GPU 모델 · 프로그램 실행 12/21) | 값 |
|---|---|
| **추천 EFEM 규격 (40×40 프레임)** | **가로 1300 × 깊이 910 × 높이 1710 mm** (바닥부터 1831 mm) |
| 지금 프레임 대비 | 1380 × 850 × 1900 mm → 가로 −80 · 깊이 +60 · 높이 −190 mm |
| 구조 재계산 | 배치 · 구조 기준 통과 · FFU 변위 0.336 mm · 1차 12.73 Hz · 응력 6.9 MPa · 프레임 61.9 kg · 보강 5개 |

노트북 추천 셀(`efem_elice/cells/recommend_WxDxH.py`)에서 같은 방식으로 계산한 값은 다음과 같습니다.

| 프로파일 | 추천 규격 (가로 × 깊이 × 높이) | 구조 재계산 |
|---|---|---|
| **40×40** | **1340 × 900 × 1710 mm** (바닥부터 1831 mm) | 기준 통과 · FFU 0.37 mm · 1차 12.8 Hz · 62.6 kg |
| 30×30 | 1340 × 900 × 1700 mm | 기준 미달 (FFU 1.12 mm · 1차 9.39 Hz) → 단면 상향 필요 |

| 여유 | 값 | 근거 |
|---|---|---|
| 로봇 선회 반경 · 최고점 ↔ 벽 · FFU | 30 mm | Kawasaki 특허 USRE45772E1 (로봇 링크–뒷벽 간격 30 mm) |
| 그 밖의 장비 ↔ 벽 · 가로재 | 10 mm | 공차 누적 약 5 mm × 안전율 2 |
| 로드포트 1대 정면 폭 | 505 mm | SEMI E63 (BOLTS) |
| 로드포트 장착면 높이 | 바닥~1386 mm | SEMI E63 (BOLTS) |
| 비교 (상용 2포트 EFEM) | — | Hirata 정면 폭 1290 mm · Hine DLP-300 1377 × 760 × 2034.5 mm |

#### 보강도 AI가 추천합니다

**보강 추천** 칸에는 AI가 예측한 **보강 필요 여부 · 보강 개수 · 40×40 승급 필요 여부**와 **보강 전 → 후** 결과가 나옵니다. 넣을 부재와 순서는 자동 보강 엔진이 정하고, **[AI로 최적의 보강안 찾기]** 를 누르면 보강이 끝난 프레임을 3D로 보여 줍니다.

| 지금 설계 (1380 × 850 × 1900 mm) | 보강 전 | 보강 후 | 기준 |
|---|---|---|---|
| FFU 장착부 변위 | 2.23 mm | **0.41 mm** | ≤ 1 mm |
| 1차 고유진동수 | 2.4 Hz | **12.0 Hz** | ≥ 10 Hz |
| 최대 응력 | 80.7 MPa | **7.2 MPa** | ≤ 70 MPa |

<p align="center">
<img src="docs/images/33.png" alt="AI 예측 탭 - EFEM 최적 규격 1300 × 910 × 1710 mm" width="49%" align="middle">
<img src="docs/images/32.png" alt="AI 예측 탭 - 보강 추천 (보강 순서와 보강 전후 효과)" width="49%" align="middle">
</p>

<img src="docs/images/36.png" alt="보강안 3D: 기존 부재는 남색, AI가 새로 추가한 보강은 분홍색, 개구부는 점선 이름표" width="600">

보강안 3D — **남색 = 기존 부재 (모델링한 보강 포함)**, **분홍 = 새로 추가한 보강**, 점선 = 도어 · 로드락 슬릿 · LPM 창 · FFU 개구부(보강을 넣지 않는 자리)

---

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
│  └─ models\            ← 엘리스에서 받은 efem_ai_model.json 을 여기에
├─ efem_elice\           엘리스에 올리는 학습 패키지 (efem_elice.zip 내용)
│  ├─ train_elice.ipynb · dataset.csv · engine\ · assets\
│  └─ cells\recommend_WxDxH.py   30×30 / 40×40 추천 + EFEM 규격(W × D × H) 셀
├─ results\              ← 엘리스 결과 elice_out\ (모델 · 표 · 그래프)
├─ patches\              12/18 기준 패치 (벽–ATM 5 mm · 내부 깊이 790 · 얼라이너 척 로봇 쪽)
└─ docs\                 파이프라인 · 흐름도 · 결과값 SVG · 엘리스 실행 과정 · GPU 가이드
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

