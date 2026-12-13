# 회의록: `refactoring` 브랜치 — 한계 상수 통합 · `loop_bench` 의존 정리 · tools 경로 · IMU 장치 인터페이스 (센서 교체 대비) · 제어 / 진입점 분리 논의

**Date**: 2026-12-14 · **세션**: [06:44]–[07:52] · **Status**: Draft
**작성**: 에이전트 (Claude Code · Opus 5.5, Pi 에서 실행, 세션 종료 시 작성) · **검토**: 류시현 [  :  ]
**직전 회의록**: `docs/meeting-notes/2026-12-14-0608-host-ros2-design-refactoring-plan.md`

## 진행

### [06:46] 세션 시작 — 진행 상황 보고 (계획 승인 없음)
- SessionStart 훅으로 시각 (06:44 KST) · `git pull` (`430ddc9..06f9263`, 문서 커밋 3 개 · `origin/refactoring` 새 브랜치) 을 확인함. 커밋 3 개 모두 회의록 · handoff · `ai-usage.md` 변경임
- P1: handoff 시퀀스 (회의록 검토 → 충전 → B17 → 리허설 → 시연 뒤 정리) 를 계획으로 보고함. 승인 대신 P2 에서 `refactoring` 작업으로 넘어감 → 충전 · B17 은 이 세션에서 진행하지 않음

### [06:47] 브랜치 전환 · 병합
- P2: `git checkout refactoring` 결과가 「Already on 'refactoring'」 였음. 06:46 의 `git status -sb` 는 `main` 이었으므로 그 사이에 브랜치가 바뀌었으나 원인은 확인하지 않음 (가설도 없음)
- P3: `main` 의 문서 커밋 2 개를 `refactoring` 에 fast-forward 하고 push 함 (`d419c57..06f9263`)

### [06:47] 정리 계획 보고 · 한계 상수 감사
- P4: 1 기준선 → 2 `loop_bench` 의존 → 3 한계 상수 이동 → 4 tools 경로 → 5 `run()` 분할 (시연 뒤) 을 보고함. 검증 = 시험 137 · 필드 단위 대조 · 양성 대조 · `--help` · Pi `--drive null` + `check_log`
- P5 「모두」 를 받아 `grep` 으로 감사함 → 처음 5 개 외에 `motor_open_loop` (`TEST_MAX_DUTY` · `RAMP_MAX` · `VBAT_MIN`) · `balance_core` (`THETA_REF_MAX_DEG` · `REF_SHIFT_MAX_DEG`) · `supervisor` (`HB_TIMEOUT_S`) · `tilt_guide` 문자열 「40」 · 사용처 0 인 `SERVO_*` · `STALL_TIMEOUT_S` 를 보고함
- P6: `pi_loop.py:78-83` 상수의 뜻을 설명함. 발견: `VBAT_MIN` 주석은 「cut-off」 이나 실제로는 시작할 때 입력한 전압만 검사하고 실행 중 차단은 없음

### [06:55] 기준선 · 한계 상수 이동 (`ff5d922`)
- 대조 스크립트 (`baseline.py` · `compare.py`, scratchpad) 를 작성함: 가짜 IMU · 가짜 lgpio · 정해진 키 입력으로 시나리오 5 개 (똑바로 세운 시작 arm 뒤 넘어짐 · arm 거부 · 놓기 시작 · B16 형식 20° · 기울이기 안내) 의 CSV · meta · 화면 출력 · 핀 호출 · `--help` · 시작 전압 검사 · 상수를 저장함
- ⚠ 첫 실행에서 스크립트가 저장소로 `chdir` 한 뒤 상대 경로로 저장해 `base_A/` · `base_A2/` 가 저장소에 생김 → 바로 scratchpad 로 옮기고 절대 경로로 고침 (커밋된 것 없음)
- 같은 코드 두 번 (A vs A2) 이 θ · u 에서 달랐음 → 원인: 상보 필터가 실측 dt 를 씀. 가짜 시계 (호출마다 1 µs, sleep 은 정확히 진행) 를 넣어 결정적으로 만듦. 남은 차이 3 종 (출력 경로 · 시작 시각 · `q_depth`) 을 제외함 → A vs A2 138,266 필드 차이 0
- 양성 대조: Kp 0.1 → 0.1001 은 12 필드 (meta 만, s4 는 u 가 0.6 에 포화되어 CSV 에 안 드러남), `REF_SHIFT_MAX_DEG` 0.999 는 761 필드에서 잡힘
- P7 지시대로 이동함 (값 변경 없음). `VBAT_MIN` 은 두 파일의 중복을 하나로 합치고 주석을 「start check only」 로 고침. 대조 138,266 필드 차이 0 · 시험 137/137 (정리 전 · 뒤 모두) · `pyflakes` 0
- P8 「pysh」 를 push 로 해석해 커밋 · push 함

### [07:14] `loop_bench` 의존 정리 (`1eef8b2`)
- P9: `LogThread` · `i2c_clock_hz` · `read_text` · `pct` 를 그대로 `src/common/runtime.py` 로 옮김. `pi_loop` 를 import 해도 `loop_bench` · `serial_link` 가 더 이상 로드되지 않음. 대조 차이 0 · 시험 137/137 · `loop_bench` · `motor_open_loop --help` 같음
- P10: 「기준선」 의 뜻 (정리 전 코드로 같은 입력을 넣어 저장한 출력) 과 보장하지 않는 것 (실제 타이밍 · 실물 동작), §4-1 baseline 과의 차이를 설명함

### [07:20] tools 경로 통일 (`ad893ac`)
- P12: `print_theta.py` 의 `sys.path.insert(0, ".")` 와 `sim_b12.py` 를 `ROOT` 방식으로 맞춤. `sim_b12` 출력 · `print_theta --help` 같음. 다른 폴더에서 `print_theta --help` 가 정리 전 exit 1 (`ModuleNotFoundError`) → 정리 후 exit 0
- 발견 (고치지 않음): `print_theta.py:30` 의 `load_calib()` 는 현재 폴더 기준 상대 경로라 다른 폴더에서는 보정 파일을 못 찾을 것으로 보임 (실행 확인 안 함, 가설)

### [07:22] 센서 교체 대비 분리 조사 → A 안 구현
- P14: MPU-6050 에 묶인 곳을 보고함 — 레지스터 설정 · `read_power` · LSB 기준 · int16 포화 · 7 값 frozen 판정 · `balance_core.py:206-207` 의 축 직접 선택 · `imu_calib` 의 박힌 축 · 부호 · 장치 생성 3 곳. A (어댑터 + 보정 파일, 추천) · B (생성만 모으기) · C (융합 센서) 를 제시함
- P15 · P16 승인으로 A 를 구현함:
  - `6bd1da3` 단계 1+2: `src/sensing/imu_device.py` (`ImuSpec` · `ImuConfigError` · 인터페이스). `Mpu6050Device` · `CONFIG` · `SPEC` 을 `mpu6050_raw.py` 로 옮기고 `health_check()` 추가. `ImuMonitor` 와 `pi_loop` CSV 원시 열이 spec 을 따름. 새 시험 2 개 (잘못된 spec 거부 · MPU 아닌 가짜 센서에서 안정화 · 포화 감지, int16 고정 변형에서 FAIL 확인). 대조 차이 0 · 139/139
  - `99fbdb2` 단계 4: `open_imu(kind)` · `--imu` (기본 `mpu6050`) 를 `pi_loop` · `motor_open_loop` · `print_theta` 에 추가, meta 에 `imu_spec` 기록. 대조: `--help` 줄 밀림 외 차이 0, 추가 필드 82. 실제 IMU `--drive null` 5 s: `check_log` PASS (n = 1000, 최대 간격 5.2 ms). 139/139
  - `2eec6f0` 단계 3: 보정 파일에 축 · 부호 (`fwd ax -1` · `vert az -1` · `rate gy -1`), 필드 이름 `ax_*`/`az_*`/`gy_*` → `fwd_*`/`vert_*`/`rate_*` (값 그대로). `tilt_inputs` · `check_axes` 추가, 포화 판정 축을 보정의 `rate_axis` 로. 대조: CSV · 화면 · 핀 호출 차이 0, 이름 바뀐 보정 필드 75 값 차이 0. 양성 대조 `rate_sign` +1 → 13,316 필드. 실제 IMU `--drive null`: `check_log` PASS, θ −0.63°. 새 시험 4 개 (커밋 파일 ↔ MPU spec · 없는 축 거부 · 90° 다시 장착해도 같은 기울기 · 옛 공식과 비트 단위 일치). 143/143
- `logs/runs/2026-11-30-*` 의 옛 분석 스크립트 6 개는 옛 import · 필드 이름을 써서 이 코드로는 돌지 않음 (그 시점 커밋에서 실행하는 것으로 둠)

### [07:45] `src` 구성 설명
- P18: `sensing` · `control` · `common` · `comm` 파일별 역할을 설명함. `loop_bench.py` · `serial_link.py` 는 지금 제어 경로에서 쓰지 않음

### [07:51] 제어 / 실행 진입점 분리 논의 (구현 없음)
- P19: 제어 법칙 · 상태 · 출력은 이미 분리되어 있고, `pi_loop.run()` (`:235-650`) 에 arm 조건 · 놓기 시행 · 정지 결정 (제어 판단) 과 200 Hz 시간표 · 실행 절차 · 기록이 섞여 있다고 설명함. `session.py` (I/O 없는 판단) · `runner.py` (주기 실행) · `pi_loop.py` (진입점) 3 층을 제안하고, tick 안 순서 유지 · 모터 입회 핀 신호 재시험 필요를 근거로 시연 뒤를 추천함. 답 없이 세션 종료

### [07:52] 세션 종료
- 이 기록은 다음 세션 (충전 · B17) 이 쓰는 `main` 에 커밋함. Pi 의 작업 트리도 `main` 으로 돌아감

## 결정 / 미결

- **결정**: `refactoring` 브랜치로 작업, `main` 문서 커밋 2 개를 fast-forward — 류시현 · 06:47
- **결정**: 한계 상수를 모두 `hw/limits.py` 로 옮김 (값 변경 없음, §3-2) — 류시현 · 06:51 · 06:55
- **결정**: `VBAT_MIN` 은 주석만 「start check」 로 고침, 실행 중 차단은 추가하지 않음 — 류시현 · 06:55
- **결정**: `loop_bench` 의존 정리 · tools 경로 통일 진행 — 류시현 · 07:14 · 07:20
- **결정**: 센서 분리 A 안 구현, 단계 3 보정 파일 형식 (축 · 부호 · 이름 변경, §8-B) 승인 — 류시현 · 07:23 · 07:33
- **결정**: 각 단계의 커밋 · push — 류시현 · 07:13 · 07:18 · 07:21 · 07:33 · 07:44
- **가정** (에이전트가 정함, 학생 확인 필요): P8 「pysh」 = push · 대조에서 출력 경로 · 시작 시각 · `q_depth` 제외 · 가짜 시계 · `src/common/runtime.py` 위치 · tools 커밋 접두어 `test:` · `ImuSpec` 검사 규칙 · 포화 판정 축을 보정의 `rate_axis` 로 · `logs/runs` 옛 스크립트를 고치지 않음 · 이 회의록 · handoff 를 `main` 에 커밋
- **미결**: 제어 판단 / 주기 실행 / 진입점 3 층 분리 (= `run()` 분할) — 류시현 · 에이전트 권고: 시연 뒤, `refactoring` 에서
- **미결**: `refactoring` 병합 조건 — 류시현 · 에이전트 권고: 모터 입회 `--drive lgpio` 짧은 실행 · 핀 신호 확인 뒤 시연 이후 병합, B14 확증이 넘어가지 않음을 기록
- **미결**: 실행 중 저전압 차단 · `loop_bench.py` / `serial_link.py` 보관 여부 · 대조 스크립트를 `tools/` 에 커밋할지 · `print_theta` 보정 파일 상대 경로 — 류시현

## 프롬프트 기록

| # | 시각 | 프롬프트 (원문) |
|---|---|---|
| P1 | [06:46] | 현재 branch의 진행 상황을 확인해봐. |
| P2 | [06:47] | 현재 브랜치를 refactoring으로 변경해 |
| P3 | [06:47] | 병합해 |
| P4 | [06:47] | 정리 계획 보고 |
| P5 | [06:51] | 한계 상수는 모두 limits.py로 옮겨 |
| P6 | [06:52] | pi_loop.py의 상수들은 무슨 뜻이야 |
| P7 | [06:55] | VBAT_MIN은 start check로만 주석을 수정하고, 한계상수들은 limits.py로 옮겨 |
| P8 | [07:13] | pysh |
| P9 | [07:14] | loop_bench 의존 정리 진행해 |
| P10 | [07:18] | 기준선은 뭐야 |
| P11 | [07:18] | commit하고 push해 |
| P12 | [07:20] | tools 경로 통일 |
| P13 | [07:21] | commit하고 push해 |
| P14 | [07:22] | 센서가 바뀌는 경우도 생각해서 분리할 방법을 확인해봐 |
| P15 | [07:23] | A번을 통해 구현해봐 |
| P16 | [07:33] | 승인 |
| P17 | [07:44] | push |
| P18 | [07:45] | 현재 src 폴더 내 파일들을 설명해줘 |
| P19 | [07:51] | 모터 제어 코드와 실제 실행 지점은 분리시키는게 낫지 않아? |
| P20 | [07:52] | /session-close |

시각은 UserPromptSubmit 훅의 `prompt_time:` (KST) 임. 대화 요약 (compaction) 은 없었음.

## 논의 흐름

### ① 시연 준비 → 코드 정리로 전환 (P2 · P4, [06:47], 제안: 학생)
- **에이전트 응답 요지**: 시연 준비를 먼저 하라고 권고했으나, 학생 지시로 `refactoring` 에서 기준선 대조를 붙인 정리를 진행함
- **이 프롬프트가 없었다면**: 충전 → B17 사전등재로 갔을 것임 (B17 은 아직 미실행)

### ② 「모두」 옮기기 (P5, [06:51], 제안: 학생)
- **에이전트 응답 요지**: 처음 계획한 5 개 외의 한계 상수 6 개 · 사용처 0 인 잔재 3 개를 감사로 찾고, 그 과정에서 `VBAT_MIN` 이 실행 중 차단이 아님을 발견함 (P6 · P7)
- **이 프롬프트가 없었다면**: `pi_loop` 상수 5 개만 옮기고, 저전압 「차단」 이 실제로는 없다는 사실이 드러나지 않았을 것임

### ③ 센서 교체 대비 (P14 · P15, [07:22] – [07:23], 제안: 학생)
- **에이전트 응답 요지**: MPU 에 묶인 곳 9 군데를 찾아 어댑터 + 보정 파일 (A) 을 추천하고 구현함. 제어 코드 (`balance_core` · `pi_loop`) 가 MPU 축 이름을 모르게 됨
- **이 프롬프트가 없었다면**: 정리는 import · 상수 위치에서 멈췄고, 축 · 부호가 코드에 박힌 상태 (§8-B 와 어긋남) 가 남았을 것임

### ④ 제어 / 진입점 분리 (P19, [07:51], 제안: 학생)
- **에이전트 응답 요지**: 이미 분리된 것과 섞인 것을 구별하고 3 층 분리를 제안함, 정지 경로를 건드리므로 시연 뒤 추천
- **이 프롬프트가 없었다면**: `run()` 분할이 「길이를 줄이는 정리」 로만 남고 ROS 노드 등 다른 진입점과의 관계가 드러나지 않았을 것임

## 규칙 개정 후보
- 리팩터링 등가 비교의 방법이 규칙에 없음 → 「동작 무영향 변경은 결정적 실행 (가짜 장치 · 가짜 시계) 의 필드 단위 대조 + 같은 코드 두 번 대조 + 양성 대조로 확인」 후보 (§5-6)
- 이 세션에서 브랜치가 확인 사이에 바뀌었음 (06:46 `main` → 06:47 `refactoring`) → 「브랜치 전환 · 커밋 · 구동 전에 `git branch --show-current` 를 실측해 보고」 후보 (§7 · §3, 구동은 `main` 코드여야 하므로)
- 오타 프롬프트 (P8 「pysh」) 를 해석해 push 함 → 「되돌리기 어려운 동작 (push 등) 은 해석이 필요한 입력이면 확인」 후보 (§7)
- 이전 후보 (12-14 06:08 회의록 3 건 · 그 이전) 는 그대로 미결

## 다음 할 일 · 관련 커밋
- [ ] 류시현: 이 회의록 · 06:08 회의록 · 12-13 15:36 회의록과 `ai-usage.md` 검토 범위를 채움
- [ ] (`main`, Pi) 지켜보며 충전 (≥ 12.1 V) → B17 사전등재 (0.6 · 20° · n = 3) — handoff 참조
- `06f9263` — `refactoring` 에 fast-forward (문서 2 개)
- `ff5d922` — 한계 상수를 `hw/limits.py` 로 (값 변경 없음), `VBAT_MIN` 주석, 잔재 삭제
- `1eef8b2` — `src/common/runtime.py` (`loop_bench` 의존 제거)
- `ad893ac` — tools `sys.path` 통일
- `6bd1da3` — IMU 장치 인터페이스 · 모니터 일반화
- `99fbdb2` — `open_imu` · `--imu`
- `2eec6f0` — 보정 파일 축 · 부호, `tilt_inputs` · `check_axes`
