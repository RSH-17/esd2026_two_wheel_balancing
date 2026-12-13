# Handoff: 시연 (12-15) 준비가 먼저 — 충전 · B17 (0.6 · 20° n = 3) · 리허설, 그 뒤 `refactoring` 브랜치의 실행 무영향 코드 정리

**Last session close**: 2026-12-14 06:38 (host PC `ryu-17`, 종료 커밋은 이 파일과 함께 생성됨)
**상태**: 이 세션은 실험 없음 (host PC). 구성 설명 · ROS 2 구성 논의 (구현 없음) · `refactoring` 브랜치 생성 (`origin/refactoring` = `d419c57`, 커밋 없음) · 코드 정리 계획 보고 (**미승인**). 직전 Pi 세션 상태 그대로: B14 런 A 10° 확증 3 / 3, B16 0.6 에서 27° 1 / 2, 배터리 약 11.66 V (충전 필요)

## 세션 시작의 순서
1. `session_start_time:` · `prompt_time:` 에 `KST` 확인. 없으면 직접 `date` · `git pull` (§1-1). 어느 기기인지 (Pi / host) 확인
2. `git log --oneline 430ddc9..HEAD --all` 로 커밋을 **전부** 확인함 (`main` · `refactoring` 양쪽)
3. 이 파일 · `docs/meeting-notes/2026-12-14-0608-host-ros2-design-refactoring-plan.md` · 직전 Pi 회의록 `2026-12-13-1536-...` 정독 → 시퀀스를 계획으로 보고 → 승인 후 착수

## 다음 작업 시퀀스 (단일)
1. 류시현이 두 회의록 (12-13 15:36 · 12-14 06:08) 과 `ai-usage.md` 검토 범위를 채움
2. (Pi, `main`) 지켜보며 충전 (≥ 12.1 V, 전압 기록) → B17 계획 보고: 상한 0.6 · 20° 놓기 n = 3 확증 (B14 와 같은 규칙, `--release-steps 20,20,20`, baseline 없음 명시), 첫 시행이 넘어지면 멈추고 보고
3. B17 결과로 류시현이 시연 설정 (10° · 0.45 또는 20° · 0.6) 을 정하고 `docs/demo-procedure.md` 4 – 6 절을 고침 → 리허설 1 회 (10 s 손대지 않기)
4. 시연 뒤 (`refactoring`) 정리 계획 승인을 받음 → host 에 `smbus2` 설치 → 정리 전 기준선 (시험 137 · `NullDrive` 등가 비교 기준 출력 · 양성 대조 Kp 0.1001) → 단계 2 `loop_bench` 의존 4 개를 공용 모듈로 → 3 `tools` 공통화 → 4 `pi_loop.run()` 분할, 단계마다 커밋 하나 · 필드 단위 대조 (대조 필드 수 보고)
5. Pi 에서 `refactoring` 시험 137 · `--drive null` 짧은 실행 · `check_log` PASS 뒤 `main` 병합

## 핵심 진입점
- 실행 (B16 형식): `python3 -m src.control.pi_loop --drive lgpio --switch on --setup hand-catch \` ` --kp 0.1 --ki 0.2 --kv 4.0 --tau-m 0.15 --i-max 0.2 --theta-ref -0.9 \` ` --tilt-plan none --max-duty 0.6 --release-steps 20,20,20 --duration 300 --out <폴더>/<이름>` (폴더는 먼저 `mkdir -p`)
- 분석: `python3 tools/release_recovery.py <csv>` · `tools/push_recovery.py` · 각도만: `tools/print_theta.py`
- 한계: `hw/limits.py` (`MOTOR_MAX_DUTY` 0.6 · `FALL_ANGLE_DEG` 40) · `pi_loop.py:78-83` (`ARM_MAX_DEG` 5 · `BAL_MAX_DUTY` 0.30 · `RELEASE_ARM_MAX_DEG` 30 · `RELEASE_GYRO_MAX_DPS` 10 · `VBAT_MIN` 9.9 — `hw/limits.py` 밖)
- 시험 137/137: `python3 -m unittest tests.test_balance_b0 tests.test_drive tests.test_motor_open_loop tests.test_supervisor tests.test_imu_stage1 tests.test_serial_link tests.test_release_recovery` (약 3 분). host 는 `smbus2` 없어 b0 · imu_stage1 import 실패

## 확정 (재론 불요)
- `refactoring` 브랜치 = 실제 실행에 영향 없는 코드 정리 — 류시현 06:30 · 06:32
- B14 런 A 확증 (10° · 0.45, 충전 뒤) · 차단 40° (r7) · 놓기 arm 30° · 출력 상한 0.6 사용 — 류시현 12-14 04:55 – 05:27
- baseline 은 시연에서 보이지 않음 · `mkdir -p` · 시작 전압 ≥ 12.1 V — 류시현 05:09 · 05:11
- 이전 확정 유지: θ_ref −0.9 · Kp 0.1 · `MOTOR_SIGN (-1, -1)` · 감시 프로세스 S1–S3 · AI trailer 없음 · 외란 정의 = 놓기 (핵심 주장)

## 안전 (구동 전에 반드시 읽음)
- 끈 없음 · 몸체 위쪽만 잡음 · 손 스위치 한 손 거리 · **앞 3 m · 뒤 2 m 비움** (큰 각도 놓기는 앞으로 세게 나감, 쫓아가지 않음)
- 출력 0.6 · 퓨즈 · 전류 제한 없음 · 모터 정지 전류 미확인 (MDD3A 연속 3 A · 5 s 미만 5 A). 충전은 지켜볼 때만. 저전압 9.9 V (가정)

## 미결 (결정할 사람: 류시현)
- 정리 범위 (단계 2 – 4, TEMP 계측 제외 권고) · host `smbus2` 설치 · 한계 상수를 `hw/limits.py` 로 옮기고 docstring 정리할지 (§3-2 계획 승인) · 정리와 시연 준비의 순서 (권고: 시연 먼저)
- ROS 2 사용 여부 · 구성 (권고: 시연 뒤, 제어 경로 한 노드 + 상태 publish, on / off Δt 비교 사전등재)
- 시연 외란 형태 (10° 놓기 · 큰 각도 놓기 · 밀기) — 밀기는 확증 없음
- 규칙 개정 후보: 이 세션 3 건 + 직전 3 건 + 이전 후보
- 가정: τ_m 0.15 · 기준각 이동 ±1.0° · Kv 4.0 · i_max 0.2 · 상보 필터 τ 1.0 s · B15 유효 밀기 ≥ 3° · 이 세션의 `main` push · fast-forward
