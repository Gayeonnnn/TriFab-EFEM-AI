# TriFab EFEM Configurator — MLP 대리모델로 EFEM 규격을 정밀 검증·추천하는 설계 자동화

**첨단AX 반도체장비 카티아설계·해석 AI 캠프 1차 프로젝트 · 3조 TriFab** — 300 mm 2포트 EFEM  
`EFEM · ATM 로봇 · LPM · FFU` · `역기구학 간섭 검증` · `3D 보 구조해석` · `자동 보강` · `MLP 대리모델` · `엘리스 A100 GPU` · `SEMI E63`

> **목표** — 장비 조합(ATM 로봇 · 로드포트 · FFU)이 정해지면, EFEM 하우징 규격을 **간섭 여유 0.1 mm 단위**와 **변위 · 응력 · 고유진동수 기준**까지 정량 검증한 값으로 확정합니다.
> 배치 → 간섭 → 구조해석 → 보강 → 규격 확정을 **한 화면, 한 번의 검토**로 끝냅니다.

> ⚠️ 장비 **STEP 원본(약 440 MB)** 과 **실행 파일(.exe)** 은 저장소에 없습니다. STEP 생성만 안 되고 나머지 기능은 모두 동작합니다.

---

## 🗺️ 전체 흐름

[![TriFab EFEM AI 파이프라인](docs/pipeline.svg)](docs/pipeline.svg)

내 PC의 자동화 프로그램이 설계 5,000건을 계산해 데이터를 만들고 → 엘리스 GPU에서 MLP를 학습하고 → 학습된 MLP를 다시 프로그램에 넣어 최적 규격을 찾습니다.  
▶ [학습 결과 보기](results/README.md) · [엘리스 실행 과정 (화면 캡처)](docs/elice_guide.md) · [흐름도 크게 보기](docs/elice_flow.svg)

---

## 🧠 사용한 AI 모델 — MLP 대리모델 (Multi-Layer Perceptron Surrogate Model)

| 항목 | 내용 |
|---|---|
| **모델명** | **MLP 대리모델** (다층 퍼셉트론 · PyTorch) — 수치 예측용 MLP 64-64 + 통과 판정용 MLP 128-128-64 |
| **하는 일** | 엔진이 1건에 0.86초 걸려 계산하는 **간섭 검증 + 3D 보 구조해석 + 자동 보강 결과 17개**를 0.12 ms에 예측합니다. 그래서 설계 20만 개를 0.21초에 평가해 좋은 후보만 남깁니다. |
| **GPU가 해 준 일** | 엘리스 A100에서 ① 모델 크기 6가지 비교 → ② 최적 모델 600회 반복 학습(54.5초) → ③ 설계 20만 개 한꺼번에 예측 |
| **왜 MLP인가** | 같은 데이터로 7종 비교 → **정확**(R² 0.98, 여유 오차 약 5 mm) · **빠름**(20만 개 0.2초) · **결과 17개를 모델 2개로 한 번에** · **numpy만으로 프로그램에 탑재** → [7종 비교 보기](docs/model_selection.md) |
| **최종 판정** | AI는 후보를 좁히는 역할만 합니다. 추천 규격과 모든 숫자는 **엔진이 다시 계산한 값**입니다. |

[![우리가 선정한 AI 모델 MLP — 어떤 모델이고 왜 골랐나](docs/model_mlp.svg)](docs/model_mlp.svg)

### 무엇을 넣으면 무엇이 나오나 — 같은 설계를 엔진과 MLP에 넣은 예

[![MLP 대리모델 입력 12개, 출력 17개와 엔진 대 AI 비교 예시](docs/model_overview.svg)](docs/model_overview.svg)

<details>
<summary>MLP는 어떻게 배우나 · 왜 마지막은 엔진으로 확인하나</summary>

[![MLP는 어떤 모델이고 어떻게 배우나](docs/mlp_learning.svg)](docs/mlp_learning.svg)

**MLP(다층 퍼셉트론)** 는 층을 일렬로 쌓은 가장 단순한 신경망입니다. 각 칸은 입력값에 **가중치**를 곱해 더한 뒤 다음 층으로 넘깁니다.  
학습은 **예측 → 엔진 정답과 비교 → 오차가 줄도록 가중치 수정** 을 설계 3,500건으로 600번 반복하는 과정입니다.

[![왜 AI(GPU)로 고르고 마지막 10개는 엔진으로 확인하나](docs/why_engine.svg)](docs/why_engine.svg)

AI 결과는 **예측값**이라 작은 오차가 있고, 엔진 결과는 **실제 계산값**입니다. 엔진은 설계마다 계산 과정이 달라 GPU로 한꺼번에 돌릴 수 없어, 20만 개를 모두 엔진으로 계산하면 약 2일이 걸립니다.  
그래서 **AI가 20만 개를 10개로 좁히고(0.2초), 엔진이 10개를 정확히 계산(약 9초)** 합니다.
</details>

---

## 🎯 결과물

### ①② 프로그램 화면 — 배치 · 간섭 검증 + 구조해석 · 자동 보강

<img src="docs/images/31.png" alt="EFEM Configurator 화면" width="900">

설계 변수를 바꾸면 3D 화면과 검증 결과가 바로 바뀝니다. 구조 기준(FFU 변위 ≤ 1 mm · 로봇 변위 ≤ 0.1 mm · 응력 ≤ 70 MPa · 1차 ≥ 10 Hz)을 못 넘으면 보강안을 자동으로 추가합니다.

### ③ 엘리스 GPU 학습 — 학습했다는 증거

<img src="docs/images/25.png" alt="AI 최적 설계 탐색 상위 10개" width="900">

엘리스 A100 GPU에서 학습 54.5초 · 설계 20만 개 탐색 0.21초 → 상위 10개를 엔진으로 확인해 **10개 모두 통과**.

<details>
<summary>학습 결과 숫자 자세히</summary>

| 단계 | 결과 |
|---|---|
| 모델 크기 비교 (6가지) | 최적 **64-64 · lr 0.003** (검증 R² 평균 0.9749) |
| 수치 예측 정확도 (14개 항목) | R² 0.9186 ~ 0.9996 |
| 판정 정확도 (3개 항목) | MLP 94.5 ~ 98.9 % · GBM 99.0 ~ 99.6 % |
| AI 최적 설계 탐색 | 200,000건 0.21초 → 조건 만족 1,443건 → 상위 10개 |
| 계산 속도 | 엔진 1건 0.86초 vs AI 1건 0.12 ms → 약 7,000배 |

<img src="docs/images/22.png" alt="하이퍼파라미터 6가지 비교 결과" width="900">
</details>

▶ [학습 결과 전체 (그래프 · 정확도 표 · 실행된 노트북)](results/README.md) · [엘리스 실행 과정 (화면 캡처)](docs/elice_guide.md)

### ④-1 추천 EFEM 규격 — 1300 × 910 × 1710 mm

엘리스에서 학습한 모델(`efem_ai_model.json`)을 프로그램에 넣고 **[AI로 최적 규격 찾기]** 를 누르면, MLP가 설계 20만 개에서 후보를 고르고 엔진이 다시 계산한 규격이 나옵니다.

[![EFEM 최적 규격 카드 읽는 법](docs/ai_tab_spec.png)](docs/ai_tab_spec.png)

**40×40 프레임 · 1300 × 910 × 1710 mm** (바닥부터 1831 mm) — 간섭 · 구조 기준 모두 통과 · FFU 변위 0.336 mm (≤ 1) · 1차 고유진동수 12.73 Hz (≥ 10) · 최대 응력 6.9 MPa (≤ 70) · 프레임 61.9 kg · 보강 5개

### ④-2 보강 추천 — 무엇을 어떤 순서로 넣으면 기준을 통과하나

[![보강 추천 카드 읽는 법](docs/ai_tab_reinforce.png)](docs/ai_tab_reinforce.png)

지금 설계(1380 × 850 × 1900 mm)에 보강 6개를 순서대로 넣으면 FFU 변위 2.23 → 0.41 mm, 1차 고유진동수 2.4 → 12.0 Hz, 최대 응력 80.7 → 7.2 MPa로 기준을 모두 통과합니다.

<details>
<summary>추천 규격 비교 · 여유 근거</summary>

| 구분 | 추천 규격 (가로 × 깊이 × 높이) | 구조 재계산 |
|---|---|---|
| **프로그램 [AI로 최적 규격 찾기]** (40×40) | **1300 × 910 × 1710 mm** (바닥부터 1831 mm) | 기준 통과 · FFU 0.336 mm · 1차 12.73 Hz · 응력 6.9 MPa · 61.9 kg · 보강 5개 |
| 추천 셀 시험 실행 (내 PC) 40×40 | 1340 × 900 × 1710 mm (바닥부터 1831 mm) | 기준 통과 · FFU 0.37 mm · 1차 12.8 Hz · 62.6 kg |
| 추천 셀 시험 실행 (내 PC) 30×30 | 1340 × 900 × 1700 mm | 기준 미달 (FFU 1.12 mm · 1차 9.39 Hz) → 단면 상향 필요 |

| 여유 | 값 | 근거 |
|---|---|---|
| 로봇 선회 반경 · 최고점 ↔ 벽 · FFU | 30 mm | Kawasaki 특허 USRE45772E1 (로봇 링크–뒷벽 간격 30 mm) |
| 그 밖의 장비 ↔ 벽 · 가로재 | 10 mm | 공차 누적 약 5 mm × 안전율 2 |
| 로드포트 1대 정면 폭 | 505 mm | SEMI E63 (BOLTS) |
| 로드포트 장착면 높이 | 바닥~1386 mm | SEMI E63 (BOLTS) |
| 비교 (상용 2포트 EFEM) | — | Hirata 정면 폭 1290 mm · Hine DLP-300 1377 × 760 × 2034.5 mm |
</details>

---

## ✅ 결론

[![한눈에 보기 — 입력, 엔진 정밀 검증, 학습 데이터, 엘리스 GPU MLP 학습, AI 탐색과 엔진 확인, 추천 규격 1300 × 910 × 1710 mm](docs/summary.svg)](docs/summary.svg)

EFEM 하우징은 장비끼리, 장비와 벽이 부딪히지 않고 프레임이 하중을 버티는 **가장 작은 크기**로 정해야 합니다.
보통은 CATIA 배치 → 간섭 확인 → NFX 해석 → 보강 → 크기 수정을 손으로 반복하지만, 이 프로그램은 같은 검토를 **한 화면에서 한 번에** 끝내고, 결과를 **간섭 여유 0.1 mm 단위 · 변위 · 응력 · 고유진동수 기준까지 정량 검증한 값**으로 남깁니다.

| 한 화면 검토 | AI 빠른 탐색 | 근거 있는 크기 | 다음 작업 연결 |
|:---:|:---:|:---:|:---:|
| 간섭(0.1 mm 단위) → 구조해석 → 보강 → 규격 | 20만 개 0.2초, 최종은 엔진 값 | SEMI E63 · 특허 · 공차 근거 | STEP · BOM · NFX 입력 파일 출력 |

<details>
<summary>어디에 쓰나요?</summary>

- **새 EFEM 개념 설계** — 장비 조합과 SEMI E63 치수를 기준으로, 340자세 간섭 여유(0.1 mm 단위)와 변위·응력·고유진동수 기준을 모두 만족하는 하우징 규격과 프레임 단면을 개념설계 단계에서 정량적으로 확정
- **장비가 바뀔 때 영향 검토** — 로봇 리치 · Z 스트로크 · 로드포트 배치 · 높이를 바꾸면 간섭 · 크기 · 보강 변화를 바로 확인
- **프레임 보강 검토** — 상세 해석 전에 보강 필요 여부와 순서를 3D로 확인
- **견적 · 협의 자료** — 추천 규격과 파트리스트(BOM)로 크기 · 무게 · 수량 공유
- **다른 장비로 확장** — 데이터셋을 다시 만들어 엘리스 GPU에서 재학습하면 다른 하우징에도 적용
</details>

---

# 📘 실행 방법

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
└─ docs\                 한눈에 보기(summary.svg) · 파이프라인 · 흐름도 · 결과값 SVG · AI 모델(MLP) 설명·비교 SVG · 엘리스 실행 과정 · GPU 가이드
```

<details>
<summary>언어 구성 — Python 프로그램인데 JavaScript가 많은 이유</summary>

계산(배치 검증 · 구조해석 · 자동 보강 · AI 예측)은 모두 **Python**(`program/engine/`)입니다. 화면은 Python이 띄운 로컬 서버(`app.py`)에 브라우저가 접속해 그리는 웹 화면이라 JavaScript로 되어 있고, 3D 표시에 쓰는 오픈소스 라이브러리 **three.js**(`program/web/lib/`, 약 2.3 MB)를 그대로 넣어 두었습니다. GitHub 언어 막대는 파일 크기로 세기 때문에 이 라이브러리 때문에 JavaScript가 많아 보입니다. 직접 작성한 JavaScript는 화면 코드 약 160 KB, Python은 약 550 KB입니다.
</details>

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

