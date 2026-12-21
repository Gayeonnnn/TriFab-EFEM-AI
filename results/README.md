# results

엘리스에서 받은 `elice_result.zip`의 `elice_out/` 내용을 이 폴더에 넣습니다.

| 파일 | 내용 |
|---|---|
| efem_ai_model.json | 학습된 모델 (프로그램 `models/`에 넣는 파일) |
| hparam_search.csv · hparam_r2.png | 하이퍼파라미터 6가지 비교 |
| metrics.csv · parity_before.png · parity_after.png · r2_compare.png · loss_curve.png | 항목별 정확도 |
| top10_ai_designs.csv · optimization.png | AI 탐색 상위 10개와 엔진 확인 |
| profile_candidates.csv · recommend_by_profile.csv | 30×30 / 40×40 추천과 EFEM 규격 (W×D×H) |

실행 기록이 남은 `train_elice.ipynb`도 `results/`에 함께 두면 엘리스 사용 증빙이 됩니다.
