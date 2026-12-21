# 엘리스 GPU 학습 결과

`efem_elice/train_elice.ipynb`를 엘리스 AI Cloud(NVIDIA A100 80GB PCIe MIG 3g.40gb)에서 실행해 나온 결과입니다.
실행 기록이 남은 노트북: [train_elice.ipynb](train_elice.ipynb)

## 사용한 AI 모델

**MLP 대리모델** (Multi-Layer Perceptron Surrogate Model, PyTorch) — 회귀 64-64 + 판정 128-128-64, 교차 확인 GBM.
대표 모델 7종(선형·다항·KNN·SVR·랜덤 포레스트·GBM·MLP)을 같은 데이터로 비교해 선정했습니다 → [선정 근거](../docs/model_selection.md)

[![대표 모델 7종 비교](../docs/model_compare.svg)](../docs/model_selection.md)

## 요약

| 항목 | 결과 |
|---|---|
| 최적 하이퍼파라미터 | 64-64 · lr 0.003 (검증 R² 평균 0.9749) |
| 최종 학습 시간 | 54.5초 (노트북 전체 279초) |
| 수치 예측 R² (14개 항목) | 0.9186 ~ 0.9996 |
| 판정 정확도 (3개 항목) | MLP 94.5 ~ 98.9 % · GBM 99.0 ~ 99.6 % |
| AI 설계 탐색 | 200,000건 0.21초 → 조건 만족 1,443건 → 상위 10개 |
| 엔진 확인 | 10개 중 10개 통과 · 최소 여유 예측 오차 평균 3.97 mm |

## 그래프

### 하이퍼파라미터 비교
![하이퍼파라미터 비교](elice_out/hparam_r2.png)

### 학습 곡선
![학습 곡선](elice_out/loss_curve.png)

### 예측 vs 엔진 계산 (보강 전)
![보강 전](elice_out/parity_before.png)

### 예측 vs 엔진 계산 (보강 후)
![보강 후](elice_out/parity_after.png)

### MLP · GBM 정확도 비교
![R2 비교](elice_out/r2_compare.png)

### AI 최적 설계 탐색
![설계 탐색](elice_out/optimization.png)

## 파일

| 파일 | 내용 |
|---|---|
| [metrics.csv](elice_out/metrics.csv) | 항목별 정확도 |
| [hparam_search.csv](elice_out/hparam_search.csv) | 하이퍼파라미터 6가지 비교 |
| [top10_ai_designs.csv](elice_out/top10_ai_designs.csv) | AI 탐색 상위 10개와 엔진 확인 |
| [efem_ai_model.json](elice_out/efem_ai_model.json) | 학습된 모델 (`program/models/`에도 있음) |
