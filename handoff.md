# Handoff: 바닥 균형 B2 – B11 — 서 있음 확증 (θ_ref −0.9 · Kp 0.1), 밀기 회복 미확증, 속도 루프 부재 가설 → 다음은 B12

**Last session close**: 2026-12-13 11:42 (Pi, 종료 커밋은 이 파일과 함께 생성됨)
**상태**: 로봇이 바닥 (매트) 에서 θ_ref −0.9 · Kp 0.1 로 서 있음 (B7 3/3). Ki 0.2 에서 작은 밀기 (1.2 – 1.9°) 회복 2/3 (`b9-3` · `b10-2` 회복, `b10-3` 넘어짐 — B10 확증 실패). 밀기 없이도 한 방향으로 굴러가다 넘어지는 런이 있음 (`b11-1`). 시연 12-15 (남은 일 약 2.5 일). 배터리 11.15 V (11:40, 충전 필요)

## 세션 시작의 순서
1. `session_start_time:` · `prompt_time:` 에 `KST` 확인. 없으면 직접 `date` · `git pull` (§1-1)
2. `git log --oneline e04350a..HEAD` 로 커밋을 **전부** 확인함 (이 세션 약 60 개)
3. 이 파일 · `docs/meeting-notes/2026-12-13-0946-floor-balance-b2-b11.md` · `logs/experiments/2026-12-13-pid-max-duty-b11.md` 정독 → 아래 시퀀스를 계획으로 보고 → 승인 후 착수

## 다음 작업 시퀀스 (단일)
1. 류시현이 12-13 09:46 회의록 · `ai-usage.md` 검토 범위를 채우고, 바퀴 지름 65 mm 의 출처 (실측 / 사양) 를 알려 줌. 배터리를 지켜보며 충전하고 셀별 전압을 잼
2. 에이전트가 B12 계획을 보고함: 속도 루프 — u_i (I 항 출력 ≈ 바퀴 속도 명령) 로 기준각을 옮김 (θ_ref_eff = θ_ref − Kv · u_i, Kv 작게 시작, 상한 0.3). 코드 · 가짜 IMU 시험 · 양성 대조 · 변형 시험
3. 승인 뒤 B12 사전등재 → 밀기 없이 45 s (u_i 가 0 근처에 머무는지) n = 1 → 밀기 (몸체 위쪽 앞, 1.5 – 4°) n = 1 → 회복이면 n = 3 확증
4. 확증 뒤 큰 외란 (목표 10°) 계획: 상한 · Kp · Kd 중 하나씩. 시연 지표 (±2° 정착 ≤ 1.5 s · 정상상태 ±0.5°) 측정 · baseline (Ki 0 또는 B7 설정) 비교

## 핵심 진입점
- 실행 예 (B10 설정): `python3 -m src.control.pi_loop --drive lgpio --switch on --setup hand-catch --kp 0.1 \` ` --ki 0.2 --theta-ref -0.9 --tilt-plan none --duration 45 --out logs/runs/<실험>/<런>`
- 분석: `python3 tools/balance_summary.py <csv>` · `python3 tools/push_recovery.py <csv>` (밀기는 `first_*` 를 봄)
- 코드: `src/control/balance_core.py` (`PDController`: kp · ki · kd · theta_ref · anti-windup) · `src/control/pi_loop.py` (`--theta-ref` `--ki` `--max-duty` `--hold-mark`, 로그 `u_i` 열)
- 시험 107/107: `python3 -m unittest tests.test_balance_b0 tests.test_drive tests.test_motor_open_loop tests.test_supervisor tests.test_imu_stage1 tests.test_serial_link`

## 확정 (재론 불요)
- B1 Q1 방향 · Q2 35° 차단 3/3 — 류시현 09:47
- 균형 각도 θ_bal (손가락 받침, 모터 OFF) −1.85 ± 0.07° (n = 3) — 그러나 제어에서는 −0.9 에서 섬 (B6 · B7)
- θ_ref −0.9 · Kp 0.1 · Kd 0 · 상한 0.3 에서 서 있음 3/3 (B7)
- 바닥 시험: 매트 · 끈 없이 사람이 받음 (35° 차단 뒤) · 프로브 없음 · Pi 배터리 전원 — 류시현 10:03 · 10:04
- 정지 뒤 IMU 이상은 note · ARMED 중 gyro_sat 이고 |θ| ≥ 30° 면 넘어짐 끝 — 류시현 10:08 · 10:19
- 이전 확정 유지: `MOTOR_SIGN (-1, -1)` · 데드존 ≤ 0.005 · 퓨즈 예외 · BMS 없음 · AI trailer 없음 · 감시 프로세스 S1–S3

## 안전 (구동 전에 반드시 읽음)
- 끈 없음: 받는 사람은 몸체 위쪽만 잡고 바퀴에 손을 대지 않음 · 손 스위치는 한 손 거리 · 주변 2 m 비움
- 자이로 ±250 dps 가 넘어질 때 포화함 (정지는 됨). 저전압 차단 9.9 V (가정). 충전은 사람이 지켜볼 때만

## 미결 (결정할 사람: 류시현)
- B12 (속도 루프) 승인 · 충전 시점 · 충전기 라벨 · 바퀴 지름 출처
- 가정으로 남은 것: 상한 0.3 · θ_ref 허용 ±5° · 정착시간 정의 (band 안 1 s 유지) · 「±2°」 를 θ_ref 기준으로 봄
- 규칙 개정 후보 3 건 (12-13 09:46 회의록) + 이전 후보
- 이전부터: 0.005 회전 · 1 회성 tick 지연 · 프로브 HIGH 비율 · T1 · 하트비트 50 ms · ROS 2 필수 여부 · 엔코더 없는 위치 drift
