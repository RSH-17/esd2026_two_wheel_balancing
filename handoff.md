# Handoff: 시연 (12-15) 준비 — 충전 · B17 (0.6 · 20° n = 3) · 리허설. `refactoring` 정리는 6 커밋 완료, 병합 · 3 층 분리는 시연 뒤

**Last session close**: 2026-12-14 07:52 (Pi, 종료 커밋은 이 파일과 함께 생성됨)
**상태**: 실험 없음. `refactoring` (`2eec6f0`, `main` 보다 코드 커밋 6 개 앞섬) 에 한계 상수 통합 · `src/common/runtime.py` · tools 경로 · IMU 장치 인터페이스 (`imu_device.py` · `open_imu` · `--imu`) · 보정 파일 축 / 부호 형식을 넣음 (모두 기준선 필드 대조 차이 0, 시험 143/143, 실제 IMU `--drive null` `check_log` PASS). **모터 경로는 바뀐 코드로 실행 안 함.** `main` (`06f9263` + 이 기록) 은 시연 코드 그대로. 배터리 약 11.66 V (충전 필요)

## 세션 시작의 순서
1. `session_start_time:` · `prompt_time:` 의 `KST` 확인. **`git branch --show-current` 가 `main` 인지 확인** (구동은 `main` 코드로만)
2. `git log --oneline --all 06f9263..` 로 `main` · `refactoring` 커밋을 전부 확인함
3. 이 파일 · `docs/meeting-notes/2026-12-14-0644-refactoring-limits-imu-interface.md` · `2026-12-14-0608-...` · `2026-12-13-1536-...` 정독 → 시퀀스를 계획으로 보고 → 승인 후 착수

## 다음 작업 시퀀스 (단일)
1. 류시현이 세 회의록 (12-13 15:36 · 12-14 06:08 · 06:44) 과 `ai-usage.md` 검토 범위를 채움
2. (Pi, `main`) 지켜보며 충전 (≥ 12.1 V, 전압 기록) → B17 계획 보고: 상한 0.6 · 20° 놓기 n = 3 확증 (B14 와 같은 규칙, `--release-steps 20,20,20`, baseline 없음 명시), 첫 시행이 넘어지면 멈추고 보고
3. B17 결과로 류시현이 시연 설정 (10° · 0.45 또는 20° · 0.6) 을 정하고 `docs/demo-procedure.md` 4 – 6 절을 고침 → 리허설 1 회 (10 s 손대지 않기)
4. 시연 뒤 (`refactoring`): 대조 스크립트를 `tools/` 에 커밋 (scratchpad 의 `baseline.py` · `compare.py` 는 재부팅 시 사라짐 → 없으면 회의록 06:44 의 설명대로 다시 작성) → 제어 판단 / 주기 실행 / 진입점 3 층 분리 계획 승인 → 구현 (필드 대조 · 양성 대조)
5. 사람 입회 `--drive lgpio` 짧은 실행 · probe 핀 신호 · `check_log` → `main` 병합 (B14 확증이 넘어가지 않음을 기록, §5-8)

## 핵심 진입점
- 실행 (B16 형식, `main`): `python3 -m src.control.pi_loop --drive lgpio --switch on --setup hand-catch \` ` --kp 0.1 --ki 0.2 --kv 4.0 --tau-m 0.15 --i-max 0.2 --theta-ref -0.9 \` ` --tilt-plan none --max-duty 0.6 --release-steps 20,20,20 --duration 300 --out <폴더>/<이름>` (폴더는 먼저 `mkdir -p`)
- 분석: `python3 tools/release_recovery.py <csv>` · `tools/push_recovery.py` · 각도만: `tools/print_theta.py`
- 한계: `main` 은 `hw/limits.py` (`MOTOR_MAX_DUTY` 0.6 · `FALL_ANGLE_DEG` 40) + `pi_loop.py:78-83`. `refactoring` 은 전부 `hw/limits.py`
- 시험: `python3 -m unittest tests.test_balance_b0 tests.test_drive tests.test_motor_open_loop tests.test_supervisor tests.test_imu_stage1 tests.test_serial_link tests.test_release_recovery` (약 3 분, `main` 137 · `refactoring` 143)

## 확정 (재론 불요)
- 한계 상수는 `hw/limits.py` 한 곳 · `VBAT_MIN` 은 시작 검사뿐 (주석 정정) — 류시현 06:51 · 06:55
- 센서 분리 A 안 · 보정 파일 축 / 부호 형식 (`fwd_*` · `vert_*` · `rate_*`) — 류시현 07:23 · 07:33
- `refactoring` = 실행 무영향 정리, 병합은 시연 뒤 · B14 런 A 확증 · 차단 40° (r7) · 놓기 arm 30° · 상한 0.6 · 시작 전압 ≥ 12.1 V
- 이전 확정 유지: θ_ref −0.9 · Kp 0.1 · `MOTOR_SIGN (-1, -1)` · 감시 프로세스 S1–S3 · AI trailer 없음 · 외란 정의 = 놓기

## 안전 (구동 전에 반드시 읽음)
- **브랜치 `main` 확인** · 끈 없음 · 몸체 위쪽만 잡음 · 손 스위치 한 손 거리 · 앞 3 m · 뒤 2 m 비움 (쫓아가지 않음)
- 출력 0.6 · 퓨즈 · 전류 제한 없음 · 모터 정지 전류 미확인 (MDD3A 연속 3 A · 5 s 미만 5 A). 충전은 지켜볼 때만. 저전압은 **시작 검사만** 9.9 V (실행 중 차단 없음)

## 미결 (결정할 사람: 류시현)
- 3 층 분리 (권고: 시연 뒤) · 병합 조건 · 실행 중 저전압 차단 · `loop_bench` / `serial_link` 보관 · `print_theta` 보정 경로 상대
- ROS 2 사용 여부 · 구성 (권고: 시연 뒤, 3 층 분리 후 진입점으로) · 시연 외란 형태 (밀기는 확증 없음)
- 규칙 개정 후보: 이 세션 3 건 + 06:08 세션 3 건 + 이전 후보
- 가정: τ_m 0.15 · 기준각 이동 ±1.0° · Kv 4.0 · i_max 0.2 · 상보 필터 τ 1.0 s · 이 세션의 「pysh」 = push · 대조 제외 필드 · `logs/runs` 옛 스크립트 미수정
