# Handoff: M2 대응 확정 · 부호 반전 · PD 실제 구동 `pi_loop` · B1 (바퀴를 띄운 PD) 3/3 보고 — 다음은 B1 승인 후 B2 (끈)

**Last session close**: 2026-12-13 05:53 (Pi, 종료 커밋은 이 파일과 함께 생성됨)
**상태**: `pi_loop --drive lgpio` 가 PD 로 모터를 구동함 (u > 0 = 앞). 바닥에서는 아직 한 번도 실행하지 않음. 시연 12-15 (남은 일 약 2.7 일). 배터리 11.32 V (Pi 가 같은 배터리를 계속 씀)

## 세션 시작의 순서
1. `session_start_time:` · `prompt_time:` 에 `KST` 확인. 없으면 직접 `date` · `git pull` (§1-1)
2. `git log --oneline d3b2ee2..HEAD` 로 커밋을 **전부** 확인함 (이 세션 약 30 개)
3. 이 파일 · `docs/meeting-notes/2026-12-13-0403-m2-sign-b0-b1.md` · `logs/experiments/2026-12-13-balance-b1.md` 정독 → 아래 시퀀스를 계획으로 보고 → 승인 후 착수

## 다음 작업 시퀀스 (단일)
1. 류시현이 12-13 04:03 회의록과 `ai-usage.md` 검토 범위를 채움
2. 류시현이 B1 판정 (Q1 방향 · Q2 35° 차단, 유효 `b1-5` · `b1-7` · `b1-8` 3/3) 을 승인 → 에이전트가 B1 실험 기록에 `b1-4..8` 실행 기록 · 결과 · 판정을 씀
3. B2 계획 (회의록 [05:52]) 승인 → `logs/experiments/2026-12-13-balance-b2.md` 사전등재: 바닥 · 주변 2 m · 끈은 약 45° 에서 걸리게 (35° 차단이 먼저) · 받침대에서 IMU 안정 → 바닥에서 손으로 수직 → Enter arm → 손을 뗌 · `--tilt-plan none --duration 15 --setup tether` · Kd 0 으로 Kp 0.02 → 0.03 → 0.045 → 0.07 → 0.1 (각 n = 1)
4. B2 실행 (류시현) · 런마다 결과 보고. 출력 상한 0.3 에 자주 닿으면 상한 변경을 따로 계획함
5. 흔들리기 시작하면 Kd 추가 계획 → 확증 · 시연 준비. M3 (명령 대 속도) 는 그 뒤

## 핵심 진입점
- B1 실행 예: `python3 -m src.control.pi_loop --drive lgpio --switch on --setup stand --kp 0.02 \` `--duration 90 --probe-pin 16 --out logs/runs/2026-12-13-balance-b1/<이름>`
- 코드: `src/control/pi_loop.py` (실제 구동 · Enter 두 번 · 비상 정지) · `balance_core.py` (`PDController`) · `drive.py` (`MOTOR_SIGN`) · `tilt_guide.py`
- 시험: `tests/test_balance_b0.py` 외 전체 96/96 (`python3 -m unittest tests.test_balance_b0 tests.test_drive tests.test_motor_open_loop tests.test_supervisor tests.test_imu_stage1 tests.test_serial_link`)

## 확정 (재론 불요)
- M2: `u_l` → 왼쪽 · `u_r` → 오른쪽, A 핀 구동 = 뒤 (3/3) → `MOTOR_SIGN = (-1, -1)` 로 u > 0 = 앞 (sign-check 통과) — 류시현 04:46 · 04:48
- 데드존: 무부하 · 명령 듀티 0.005 이하 (분해 안 됨). M3 는 각도 루프 뒤 — 류시현 04:23
- 전원: 배터리 → buck → Pi, 별도 선 → 손 스위치 → MDD3A (스위치는 모터 전원만) — 류시현 04:10. 충전기는 일반 (밸런스 없음). 셀 4.07 · 4.08 · 4.05 V (04:12)
- 점퍼: GPIO13 → 1 kΩ → GPIO16 (MDD3A M1B 연결 유지) — 류시현 05:15
- 이전 확정 유지: 퓨즈 없이 시연까지 예외 · 3S BMS 없음 · MDD3A LOW/LOW 브레이크 · AI trailer 없음 · 감시 프로세스 S1–S3

## 안전 (구동 전에 반드시 읽음)
- 단락을 끊을 장치 없음. 시작 조건 · 이상 시 `q` → 손 스위치 OFF · 끝나면 배터리 분리
- 구동은 감시 프로세스 아래에서만 (도구가 강제). 35° 차단은 B1 에서 핀 신호로 확인됨
- 저전압 차단 9.9 V (가정). 충전은 사람이 지켜볼 때만, 충전 후 셀별 전압을 잼

## 미결 (결정할 사람: 류시현)
- B1 판정 승인 · B2 계획 승인 · 충전기 라벨 (출력 전압 · 전류)
- 원인 미확인: 0.005 에서 회전 · 모터 런의 1 회성 tick 지연 (8.5 · 7.6 ms) · 프로브 HIGH 비율 (앨리어싱 가설)
- 이전부터: T1 듀티 편향 · 하트비트 50 ms 가정 · ROS 2 필수 여부 · 엔코더 없이 위치 drift · 규칙 개정 후보 (12-13 3 건 + 이전) · 비어 있는 검토 기록
