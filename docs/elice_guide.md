# 엘리스 GPU 학습 과정 (실행 기록)

자동화 프로그램이 만든 학습 데이터(`dataset.csv`)를 엘리스 AI Cloud GPU에서 학습시키고,
학습된 모델을 다시 프로그램에 넣기까지의 과정을 실제 화면으로 정리했습니다. (2026-12-21 실행)

| 항목 | 내용 |
|---|---|
| 기관 | 이젠아카데미 (ezen.elice.io) → AI Cloud |
| 인스턴스 | 5팀 인스턴스_G 40 |
| GPU | NVIDIA A100 80GB PCIe MIG 3g.40gb · torch 2.14.1+cu130 |
| 올린 파일 | `efem_elice.zip` (train_elice.ipynb · dataset.csv · engine/ · assets/) |
| 받은 파일 | `elice_result.zip` (elice_out/ · 실행된 train_elice.ipynb) |

---

## 1. 인스턴스 접속

**기관 로그인 후 화면**

![기관 로그인 후 화면](images/01.png)

**이젠아카데미 → 만들어진 인스턴스**

![인스턴스 목록](images/02.png)

**인스턴스 화면**

![인스턴스 화면](images/03.png)

**인스턴스 상세** (GPU 사양 확인)

![인스턴스 상세](images/04.png)

**연결 → 웹 실행 환경 사용** (Jupyter가 열림)

![웹 실행 환경](images/05.png)

## 2. 파일 올리고 압축 풀기

**Jupyter → Upload로 `efem_elice.zip` 업로드**

![업로드](images/06.png)

**New → Terminal**

![터미널](images/07.png)

**압축 풀기** (터미널에 입력)

```bash
python -m zipfile -e efem_elice.zip .
```

![압축 풀기](images/08.png)

**압축이 풀린 상태** (`efem_elice/` 폴더)

![압축 풀린 상태](images/09.png)

## 3. 노트북 실행

**`efem_elice/train_elice.ipynb` 열기**

![노트북 열기](images/10.png)

**노트북 코드** (1 라이브러리·장치 → 2 데이터 → 3 하이퍼파라미터 → 4 최종 학습 → 5 최적 설계 탐색 → 6 저장)

![노트북 코드 1](images/11.png)
![노트북 코드 2](images/12.png)
![노트북 코드 3](images/13.png)
![노트북 코드 4](images/14.png)
![노트북 코드 5](images/15.png)
![노트북 코드 6](images/16.png)

**Cell → Run All**

![Run All](images/17.png)
![실행 중](images/18.png)

## 4. 실행 결과

**① 장치 확인** — `cuda NVIDIA A100 80GB PCIe MIG 3g.40gb | torch 2.14.1+cu130`

![장치](images/19.png)

**② 데이터 읽기** — 5,000건, 학습 3,500 / 검증 500 / 시험 1,000

![데이터 1](images/20.png)
![데이터 2](images/21.png)

**③ 하이퍼파라미터 비교** (은닉층 3종 × 학습률 2종 = 6가지) — 최적 `64-64, lr 0.003` (검증 R² 평균 0.9749)

![하이퍼파라미터](images/22.png)

**④ 최종 학습(최적 설정) + 비교 모델(GBM)** — 최종 학습 54.5초, 판정 정확도 MLP 94.5 % / GBM 99.0 %

![최종 학습](images/23.png)
![최종 학습 2](images/24.png)

**⑤ AI 최적 설계 탐색(GPU) → 엔진으로 최종 확인** — 200,000건 0.21초 → 조건 만족 1,443건 → 상위 10개, 엔진 재계산 10개 모두 통과

![탐색](images/25.png)
![엔진 확인](images/26.png)

**⑥ 모델 저장** — `elice_out/efem_ai_model.json`

![저장](images/27.png)

## 5. 결과를 내 PC로 가져오기

터미널에서 결과를 하나로 묶습니다. (한 줄씩 입력)

```bash
cd ~/efem_elice
python -m zipfile -c elice_result.zip elice_out train_elice.ipynb
```

![결과 묶기](images/28.png)

Files 탭에서 `elice_result.zip`의 **체크박스**를 선택하고 **Download** (이름을 클릭하면 편집기로 열리므로 주의)

![다운로드](images/29.png)

## 6. 프로그램에 모델 넣기

`elice_result/elice_out/efem_ai_model.json` → 자동화 프로그램의 `models/` 폴더에 복사

![models 폴더](images/30.png)

프로그램을 다시 켜면 ③단계 **AI 예측** 탭에 엘리스에서 학습한 모델 정보(학습 환경 Elice GPU, 날짜, 정확도)와 AI 예측 vs 엔진 비교가 나옵니다.

![AI 예측 탭 1](images/31.png)
![AI 예측 탭 2](images/32.png)
![AI 예측 탭 3](images/33.png)

## 오류와 해결

**`ModuleNotFoundError: No module named 'numpy'`**

![오류](images/34.png)

엘리스 인스턴스에 numpy, PyTorch 같은 라이브러리가 아직 설치되어 있지 않아서 난 오류입니다.
노트북 첫 셀의 설치 줄을 아래처럼 바꿔 numpy까지 설치되게 했습니다.

```python
# 변경 전
!pip install -q torch pandas scikit-learn matplotlib
# 변경 후
%pip install -q numpy torch pandas scikit-learn matplotlib
```

그 밖에 겪은 문제

| 증상 | 원인 | 해결 |
|---|---|---|
| `bash: elice_out: command not found` | 명령이 두 줄로 나뉘어 입력됨 | `python -m zipfile -c elice_result.zip elice_out train_elice.ipynb`를 한 줄로 입력 |
| `elice_result.zip is not UTF-8 encoded` | zip 이름을 클릭해 편집기로 열림 | 체크박스 선택 후 Download |
| `Delete Failed: A directory must be empty` | 파일 화면에서는 빈 폴더만 삭제 가능 | 결과를 받은 뒤 터미널에서 `rm -rf ~/efem_elice` |
| `FileNotFoundError` (노트북 실행 중) | 노트북을 연 채로 폴더를 지움 | 노트북을 닫고 다시 열어 Kernel → Restart & Run All |
