# Handoff: 속도 루프 · 10° 놓기 — 회복한 시행은 정착 0.69 s 이지만 확증 실패 (넘어짐 1/5), 다음은 충전 뒤 b14-a2

**Last session close**: 2026-12-13 15:31 (Pi, 종료 커밋은 이 파일과 함께 생성됨)
**상태**: 속도 루프 (v̂ = u 저역통과, Kv 4.0) 와 출력 상한 0.45 로 10° 놓기를 회복함. 하지만 B13 에서 4/5 회복이라 확증 실패. 적분 상한 0.2 (B14) 는 충전 전 10.91 V 에서 1/1 넘어짐. 넘어진 시행은 모두 뒤로 넘어졌고, 기준각 이동이 +1.0° 상한에 1 s 넘게 붙어 있었음. 시연 12-15 (남은 일 약 1.5 일). 배터리 10.90 V (15:27, 충전 필요)

## 세션 시작의 순서
1. `session_start_time:` · `prompt_time:` 에 `KST` 확인. 없으면 직접 `date` · `git pull` (§1-1)
2. `git log --oneline 2a60f3f..HEAD` 로 커밋을 **전부** 확인함 (이 세션 약 35 개)
3. 이 파일 · `docs/meeting-notes/2026-12-13-1148-speed-loop-release-b12-b14.md` · `logs/experiments/2026-12-13-imax-b14.md` 정독 → 아래 시퀀스를 계획으로 보고 → 승인 후 착수

## 다음 작업 시퀀스 (단일)
1. 류시현이 12-13 11:48 회의록 · `ai-usage.md` 검토 범위를 채움. 지켜보며 충전한 뒤 팩 · 셀 전압을 잼
2. `b14-a2` 실행 (B14 사전등재 그대로, i_max 0.2, 10° × 3, 시행마다 타이머로 10 s 기다림). 첫 시행이 넘어지면 거기서 멈추고 보고함 (§4-2)
3. 통과면 baseline `b14-b` (Kv 0) × 3 → B14 판정. 넘어지면 기준각 이동 상한 1.0 → 2.0° 계획 (B15) 을 보고함
4. 확증되면 시연 절차 (10° 놓기 · 지표 표시) 를 정리함

## 핵심 진입점
- 실행 (B14 A): `python3 -m src.control.pi_loop --drive lgpio --switch on --setup hand-catch \` ` --kp 0.1 --ki 0.2 --kv 4.0 --tau-m 0.15 --i-max 0.2 --theta-ref -0.9 \` ` --tilt-plan none --max-duty 0.45 --release-steps 10,10,10 --duration 300 --out logs/runs/2026-12-13-imax-b14/b14-a2`
- 분석: `python3 tools/release_recovery.py <csv>` (시행별, `fix_*_5_10s` = 정상상태) · 로그 열 `u_i` `v_hat` `theta_ref_eff` `seg` (r10 등)
- 코드: `src/control/balance_core.py` (`PDController` kv · tau_m · i_max, `BalanceCore.end_trial`) · `src/control/pi_loop.py` (`--release-deg/--release-steps`, `RELEASE_ARM_MAX_DEG` 10)
- 시험 137/137: `python3 -m unittest tests.test_balance_b0 tests.test_drive tests.test_motor_open_loop tests.test_supervisor tests.test_imu_stage1 tests.test_serial_link tests.test_release_recovery` (약 3 분)

## 확정 (재론 불요)
- 외란은 초기 기울기 놓기 (θ − θ_ref 목표 ±0.5°, |gyro0| ≤ 10 dps 를 코드가 강제) — 류시현 14:28
- 놓기 모드에서만 arm 한계 10°, 똑바로 세운 arm 은 5° — 류시현 14:48 · 출력 상한 0.45 — 류시현 15:04
- 바퀴 지름 65 mm 는 사양값 — 류시현 13:54 · `b12-3` 무효 · `b12-6` 무효 (탐색 정보로만)
- 이전 확정 유지: θ_ref −0.9 · Kp 0.1 · `MOTOR_SIGN (-1, -1)` · 35° 차단 · 감시 프로세스 S1–S3 · AI trailer 없음

## 안전 (구동 전에 반드시 읽음)
- 끈 없음: 몸체 위쪽만 잡음 · 손 스위치 한 손 거리 · 앞쪽 2 m 비움 (10° 놓기는 앞으로 세게 나감)
- 사다리 시행 사이 출력은 `write(0, 0)` (heartbeat 유지, 핀 LOW 시험 확인). 충전은 지켜볼 때만. 저전압 9.9 V (가정)

## 미결 (결정할 사람: 류시현)
- 감시 프로세스가 출력 폴더 없이 보고 파일을 쓰다 죽는 버그 수정 (`makedirs` + 시험, 에이전트 권고)
- 가정으로 남은 것: τ_m 0.15 · 기준각 이동 ±1.0° · Kv 4.0 · i_max 0.2 · |gyro0| 10 dps · 정상상태 창 5 – 10 s
- 규칙 개정 후보 3 건 (12-13 11:48 회의록) + 이전 후보 · `ffmpeg` 설치 (영상 분석)
- 이전부터: 셀별 전압 · 엔코더 없는 위치 drift · ROS 2 필수 여부
