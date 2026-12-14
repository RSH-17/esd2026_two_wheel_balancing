# Handoff: 충전 → B30 → θ\* → B31 → K\* → B32 → 시연 설정 · 리허설 (12-15 시연)

**Last session close**: 2026-12-14 22:23 (host PC, 종료 커밋은 이 파일과 함께 생성됨)
**상태**: B30 (θ_ref −0.9 / +0.05 / +0.7) · B31 (Kv 4.0 대 0) · B32 (Kd 0.0025 대 0) 사전등재 완료, 셋 다 실행 전. 순서 B30 → B31 → B32 → 시연 준비 · 리허설 (류시현 21:45). 세 실험의 ±10/20° 런 시작 하한 11.65 V, 시연 · ±20° 초과 각도는 11.8 V (류시현 22:23). 코드 (`src/`) 변경 없음

## 세션 시작의 순서
1. `session_start_time:` · `prompt_time:` 의 `KST` 확인. **`git branch --show-current` 가 `main` 인지 확인** (§7-6)
2. `git log --oneline --all afe17b3..` 로 커밋을 전부 확인함
3. 이 파일 · `docs/meeting-notes/2026-12-14-2000-b30-b31-b32-prereg-control-law.md` · `logs/experiments/2026-12-14-theta-ref-compare-b30.md` 정독 → 시퀀스를 계획으로 보고 → 승인 후 착수

## 다음 작업 시퀀스 (단일)
1. 류시현이 20:00 · 18:01 · 14:41 회의록과 ai-usage 행을 검토함
2. 충전 (지켜볼 때만) → 시작 ≥ 11.65 V
3. **B30** (Pi): A `b30-a` → Z `b30-z` → N `b30-n`, 각 `--release-steps=20,-20,20,-20,20,-20`, 첫 넘어짐에서 멈춤 → `check_log` · `tools/theta_ref_compare.py A=… Z=… N=…` → 수치 표 보고 (조건별 시작 전압 범위 포함)
4. 류시현이 θ\* 를 정함 (R3 추천, 확증된 값만)
5. `tools/theta_ref_compare.py` 에 흘러감 표시 · 오프라인 v̂ 를 더함 → 양성 대조 (Kv 4.0 런에서 로그 `v_hat` 과 필드 단위 같음) → 커밋
6. **B31**: `b31-x` (Kv 0, `10,-10`) → K4 · K0 · K0 · K4 · K4 · K0 (각 `20,-20`) → 보고 → 류시현이 K\* 를 정함
7. `tools/jitter.py` 에 9 – 30 Hz RMS 를 더함 → 양성 대조 (B22 3-1 표 θ 0.043 · 0.084 · 0.058°, gyro 3.8 · 6.4 · 4.8 dps) → 커밋
8. **B32**: `b32-x` (Kd 0.0025, `10,-10`) → D0 · D2 · D2 · D0 · D0 · D2 (각 `20,-20`) → 보고
9. 류시현이 시연 설정을 정함 (출력 상한 · 각도 · θ\* · Kv · Kd, 확증된 조합만) → `docs/demo-procedure.md` 수정 (명령 인자 · 차단 40° · 시작 ≥ 11.8 V · 모터 스위치 ON · 앞 / 뒤 3 m) → 리허설
10. 시연 뒤: B27 (G1 제거, 사전등재 문서부터) → 보고서 마무리 (문장 단위 대조 §6-8)

## 핵심 진입점
- 분석: `tools/check_log.py <csv> --rate 200` · `tools/theta_ref_compare.py` (R1 · R2) · `tools/release_recovery.py` · `tools/release_windup.py` · `tools/jitter.py` · `tools/window_terms.py` · `tools/vbat_outcome.py` · `tools/drive_bias.py --after`
- 기록: `logs/experiments/2026-12-14-{theta-ref-compare-b30,speed-loop-ablation-b31,kd-confirm-b32}.md`
- 명령 꼴: `python3 -m src.control.pi_loop --drive lgpio --switch on --setup hand-catch --kp 0.1 --ki 0.2 --kd <값> --kv <값> --tau-m 0.15 --i-max 0.2 --theta-ref <값> --tilt-plan none --max-duty 0.6 --duration 500 --release-steps=<각도들> --out <경로>` (100 자씩 끊어 줌)

## 확정 (재론 불요)
- B30 판정 R1 – R3 · R2 경계 0.1 s · B31 설계 · Kd 0 유지 · 실행 전 예측 · B32 Kv = K\* · 순서 · 시작 하한 (위 상태)
- `MOTOR_MAX_DUTY` 0.8 (런마다 `--max-duty`) · 놓기 arm 31.5° · 차단 40° · AI trailer 없음 · 규칙 r8 · r9
- 확증된 놓기 조합은 아직 0.6 · θ_ref −0.9 · Kv 4.0 · Kd 0 · 앞 +20 / +25 / +30° 뿐 · 시연 Kd 0 · Kv 4.0 (12:10, B32 뒤 재결정)

## 안전 (구동 전에 반드시 읽음)
- **브랜치 `main` 확인** · **모터 스위치 ON 확인** · 끈 없음 · 손 스위치 한 손 거리 · **앞 · 뒤 3 m 비움 (B31 K0 은 옆 2 m 도)** · **시작 전압을 명령 전에 받음**
- θ_ref 를 바꾸면 세울 때 흘러갈 수 있음 · K0 은 놓은 반대쪽으로도 달려 나갈 수 있음 · 퓨즈 없음 (시연까지 예외) · arm 상태로 들어 올리지 않음

## 미결 (결정할 사람: 류시현)
- B31 · B32 결과의 시연 반영 여부 (B32 뒤) · 시연 각도 · arm 31.5° 유지 · B27 시점
- 미뤄 둔 것: `sweep_log` 6.7 s 의 7.6 ms 간격 · `b26-c1` LOW 1.46 ms · 전체 pytest 2 분 초과 · IMU θ_g 대조 (14:33 승인) · G2
- 규칙 후보: 이전 25 건 + 이 세션 2 건 (「없다」 전 보고서 · 기록 검색 · 순서 변경 시 관련 기록 함께 덧붙임)
- 가정: R2 경계 0.1 s · 흘러감 1.5 m · B32 부작용 1.5 배 · 「B3, 321」 = B31 · B32
