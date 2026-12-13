# Handoff: 10° 놓기 확증 (B14 3/3) · 차단 40° · 0.6 에서 27° 는 한계 근처 (1/2), 다음은 충전 뒤 B17 (0.6 · 20° n = 3) 계획

**Last session close**: 2026-12-14 05:52 (Pi, 종료 커밋은 이 파일과 함께 생성됨)
**상태**: B14 런 A (Kv 4.0 · i_max 0.2 · 상한 0.45) 가 충전 뒤 10° 놓기 3/3 통과 → 핵심 주장 확증 (±2° 0.47 ± 0.04 s), baseline Kv 0 은 2/3 넘어짐. 시연 절차 초안 · 리허설 r1 완료. 학생이 시연 외란을 밀기로 바꾸려 함 → b15-0 (0.45) 은 자이로 약 80 dps 밀기에 넘어짐. 차단 35 → 40° (r7) · 놓기 arm 30° · 상한 0.6 으로 사다리 B16: 10 – 27° 회복, 30° 넘어짐, 27° 재시도 넘어짐. 시연 12-15. 배터리 약 11.66 V (충전 필요)

## 세션 시작의 순서
1. `session_start_time:` · `prompt_time:` 에 `KST` 확인. 없으면 직접 `date` · `git pull` (§1-1)
2. `git log --oneline 86b68c8..HEAD` 로 커밋을 **전부** 확인함 (이 세션 약 25 개)
3. 이 파일 · `docs/meeting-notes/2026-12-13-1536-b14-confirm-push-ladder-b15-b16.md` · `logs/experiments/2026-12-14-release-ladder-b16.md` · `docs/demo-procedure.md` 정독 → 아래 시퀀스를 계획으로 보고 → 승인 후 착수

## 다음 작업 시퀀스 (단일)
1. 류시현이 12-13 15:36 회의록 · `ai-usage.md` 검토 범위를 채움. 지켜보며 충전 (≥ 12.1 V), 전압 기록
2. B17 계획을 보고함: 출력 상한 0.6 에서 20° 놓기 n = 3 확증 (B14 와 같은 규칙, 런 하나 `--release-steps 20,20,20`, baseline 없음은 승인 시 명시). 첫 시행이 넘어지면 멈추고 보고
3. B17 결과로 시연 설정 (10° · 0.45 확증 또는 20° · 0.6) 을 류시현이 정하고 `docs/demo-procedure.md` 4 – 6 절을 고침. 외란이 밀기면 밀기 확증이 없다는 점을 문서에 적음
4. 시연 설정으로 리허설 1 회 (10 s 손대지 않기 지킴)

## 핵심 진입점
- 실행 (B16 형식): `python3 -m src.control.pi_loop --drive lgpio --switch on --setup hand-catch \` ` --kp 0.1 --ki 0.2 --kv 4.0 --tau-m 0.15 --i-max 0.2 --theta-ref -0.9 \` ` --tilt-plan none --max-duty 0.6 --release-steps 20,20,20 --duration 300 --out <폴더>/<이름>` (폴더는 먼저 `mkdir -p`)
- 분석: `python3 tools/release_recovery.py <csv>` (놓기) · `python3 tools/push_recovery.py <csv>` (밀기 1 회) · 각도만 보기: `python3 tools/print_theta.py`
- 한계: `hw/limits.py` (`FALL_ANGLE_DEG` 40 · `MOTOR_MAX_DUTY` 0.6) · `src/control/pi_loop.py` `RELEASE_ARM_MAX_DEG` 30
- 시험 137/137: `python3 -m unittest tests.test_balance_b0 tests.test_drive tests.test_motor_open_loop tests.test_supervisor tests.test_imu_stage1 tests.test_serial_link tests.test_release_recovery` (약 3 분)

## 확정 (재론 불요)
- B14 런 A 확증 (10° · 0.45, 충전 뒤) — 사전등재 규칙 · b14-a2 시행 1 · b14-b2 무효 (류시현 04:55 · 05:02)
- 차단 40° (AGENTS.md r7) · 놓기 arm 30° · 출력 상한 0.6 사용 — 류시현 05:25 · 05:27. 누운 각도 +60° / −74°
- baseline 은 시연에서 보이지 않음 · 폴더 버그는 `mkdir -p` · 시작 전압 ≥ 12.1 V — 류시현 05:09 · 05:11
- 이전 확정 유지: θ_ref −0.9 · Kp 0.1 · `MOTOR_SIGN (-1, -1)` · 감시 프로세스 S1–S3 · AI trailer 없음 · 외란 정의 = 놓기 (핵심 주장)

## 안전 (구동 전에 반드시 읽음)
- 끈 없음 · 몸체 위쪽만 잡음 · 손 스위치 한 손 거리 · **앞 3 m · 뒤 2 m 비움** (큰 각도 놓기는 앞으로 세게 나감, 쫓아가지 않음)
- 출력 0.6 · 퓨즈 · 전류 제한 없음 · 모터 정지 전류 미확인 (MDD3A 연속 3 A · 5 s 미만 5 A). 충전은 지켜볼 때만. 저전압 9.9 V (가정)

## 미결 (결정할 사람: 류시현)
- 시연 외란 형태 (10° 놓기 · 큰 각도 놓기 · 밀기) — 밀기는 확증 없음 (B15 탐색만)
- 시연 절차 문서 검토 · 규칙 개정 후보 3 건 (이 세션 회의록) + 이전 후보
- 가정으로 남은 것: τ_m 0.15 · 기준각 이동 ±1.0° · Kv 4.0 · i_max 0.2 · 상보 필터 τ 1.0 s (모터 켠 상태 재측정 없음) · B15 유효 밀기 ≥ 3°
- 이전부터: 감시 프로세스 폴더 버그 수정 · 셀별 전압 · 엔코더 없는 위치 drift · ROS 2 필수 여부 · `ffmpeg`
