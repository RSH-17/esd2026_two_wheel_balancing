# AI 사용 기록

이 파일은 **필수**입니다 (`AGENTS.md` §6-3). 에이전트와 일한 세션마다 한 줄을 추가합니다. 보고서의 「AI 사용 고지」 는 이 표에서 만듭니다.
세션 종료 절차 (`/session-close`) 에서 에이전트가 초안을 추가하고, 학생이 「검토한 범위」 를 직접 고칩니다. 항목은 「~함」 체로 적습니다.

- **한 일**: 에이전트가 만든 것 · 고친 것 · 조사한 것 (파일 이름이나 커밋으로)
- **학생이 검토한 범위**: 직접 읽고 확인한 부분. 「전부 검토」 처럼 쓰지 말고 무엇을 어떻게 확인했는지 적습니다
  (예: 「`ctrl/pid.py` 를 읽고 시뮬레이터 계단응답으로 확인함」, 「표 2 의 수치를 로그와 대조함」)
- 에이전트가 틀린 것을 학생이 잡았다면 그것도 적습니다 — 그 기록이 다음 규칙 개정의 근거가 됩니다

| 날짜 | 도구 · 모델 | 한 일 | 학생이 검토한 범위 | 회의록 |
|---|---|---|---|---|
| YYYY-MM-DD | <예: Kiro · Auto> | <예: `tools/plot.py` 작성함> | <예: 출력 그림을 로그와 대조함> | `docs/meeting-notes/<파일>` |
| 2026-11-24 | Claude Code · Opus 5 | `AGENTS.md` 전문을 읽고 절별로 설명함, §9 개정 이력 r0 · r1 행을 `git log` 실측 날짜로 채움 (`d1f4601`), 세션 기록 3 건 작성함 | `<학생이 채움 — §6-3>` | `docs/meeting-notes/2026-11-24-1151-rules-revision-history.md` |
| 2026-11-24 | Claude Code · Sonnet 5 | GPIO/I2C 라이브러리(`lgpio`, `smbus2`) 선정 근거와 장단점을 정리함, 설치 전 호스트 상태(`uname` · `groups` · `apt-cache policy`)를 점검함, 패키지명 오류(`python-smbus3` → `python3-smbus2`)를 정정함, 설치 완료를 `dpkg -l` 로 확인함, I2C 통신 확인 절차(`i2cdetect` · `WHO_AM_I`)를 제시함 | `<학생이 채움 — §6-3>` | `docs/meeting-notes/2026-11-24-0941-lgpio-smbus2-setup.md` |
| 2026-11-24 | Claude Code · Sonnet 5 | `src/sensing/mpu6050_raw.py` 작성함(`af7f54e`), WHO_AM_I·raw 값을 직접 실행해 검증함, 가독성 요청에 따라 ACC/GYRO 레이블 출력으로 수정함(`cd9b8e0`), raw LSB 단위를 설명함. 세션 시작 시각 실측(§1-1)을 또 누락함(3 연속) | `<학생이 채움 — §6-3>` | `docs/meeting-notes/2026-11-24-0946-imu-raw-read.md` |
| 2026-11-24 | Claude Code · Sonnet 5 | i2cdetect 미응답 원인을 「quick-write probe 비호환」으로 잘못 추정했던 것을 학생 피드백(GND 연결 불량)으로 정정함(`e5b3cb3`), 미결 5 건을 추천 우선으로 설명함, 학생이 결정한 trailer 미사용·§8-B 문장 유지를 `AGENTS.md` §9 r2 에 기록함(`f42795e`), CLI/제어 루프 주기 결정을 handoff 에 반영함(`273cc08`). 세션 시작 시각 실측(§1-1)을 또 누락함(4 연속) | `<학생이 채움 — §6-3>` | `docs/meeting-notes/2026-11-24-1006-decisions-and-correction.md` |
| 2026-11-24 | Claude Code · Sonnet 5 | 세션 시작 시각 실측을 처음 턴에서 성공함(4 연속 재발 종료), §1-1 미결 상세 설명함, 학생 제안으로 `.claude/settings.json` 에 SessionStart 훅(`date`+`git pull` 자동 실행·주입) 을 `update-config` 스킬로 추가하고 pipe-test·`jq -e`·디코딩 실행으로 검증함, `AGENTS.md` §1-1 문구와 §9 r3 를 갱신함(`37ee535`) | `<학생이 채움 — §6-3>` | `docs/meeting-notes/2026-11-24-1020-session-start-hook.md` |
| 2026-11-25 | Claude Code · Opus 5.5 | SessionStart 훅 결과 부재를 확인하고 첫 턴에 직접 `date`·`git pull` 실행함, 훅 명령을 손으로 재현해 원인(노트북 jq 미설치, exit 127)을 특정함, 승인 후 훅을 jq 없는 일반 stdout + `exit 0` 으로 바꾸고 파싱한 명령을 실행해 검증함, `AGENTS.md` §9 r4 를 기록함(`0eb06ee`) | `<학생이 채움 — §6-3>` | `docs/meeting-notes/2026-11-25-0229-hook-jq-fix.md` |
| 2026-11-25 | Claude Code · Opus 5.5 | SessionStart 훅(r4)이 노트북에서 동작함을 확인함, 아두이노 Uno R3 시리얼 연결 방법(USB · 레벨 · 자동 리셋 · 프로토콜 · watchdog)을 설명함, IMU 위치 A/B · 2 단계 방식 · ROS 2 사용의 장단점을 비교함, 학생이 결정한 「제어는 순수 Python 스레드, ROS 2 는 파라미터 · 모니터링만」 구조를 기록함, 1 단계(시리얼 링크 + 실부하 Δt 측정) 계획을 보고함(미승인). 코드 변경 없음 | `<학생이 채움 — §6-3>` | `docs/meeting-notes/2026-11-25-0239-arduino-serial-architecture.md` |
| 2026-11-25 | Claude Code · Opus 5.5 | Pi 에서 SessionStart 훅 동작을 처음 확인함, Pi 시간대가 UTC 임을 진단하고 KST 변경 명령을 제시함(학생 실행), `firmware/serial_link` · `src/comm/serial_link.py` · pty 시험 10 개를 작성함(`06781e6` · `d13c752`), `arduino-cli` 1.6.0 을 sha256 검증 후 설치하고 컴파일함, RTT 205 ms 이상값이 측정 도구 문제임을 계측으로 확정하고 고침(`a44e2ad` · `d13c752`), `src/control/loop_bench.py` 를 작성함(`6c0e9f5`), 사전등재 실험 3 개(baseline · 원인 분리 · GIL 전환 간격)를 실행 · 기록함(`3929346`…`1a4dd86`). 원인 추적은 학생 결정으로 보류함 | `<학생이 채움 — §6-3>` | `docs/meeting-notes/2026-11-25-0309-arduino-serial-link-stage1.md` |
| 2026-11-30 | Claude Code · Opus 5.5 (자료 조회에 web-fetch 하위 에이전트 3 회 사용) | 진행 상황을 이력 · 실험 기록과 대조해 설명함, Uno 에 IMU · 모터를 맡기는 안의 문제점과 GND 를 검토함, Pi 단독 4 단계 계획을 보고함 (1 단계 미승인), MDD3A · BCM2711 데이터시트와 `lgpio` 소스를 읽어 핀 · PWM 채널 · 정지 순서를 검토함. 드라이버 모델을 확인하기 전에 제시한 EN 핀 정지 대책과 하드웨어 PWM 추천을 데이터시트 확인 후 정정함, 외부 자동 정지 장치를 필수로 둔 조건을 철회함. PWM 방식은 학생이 결정함. 코드 변경 · 측정 없음 | `모터 제어 방법에 대해 검토하고 소프트웨어 방식을 택함.` | `docs/meeting-notes/2026-11-30-0153-pi-only-software-pwm.md` |
| 2026-11-30 | Claude Code · Opus 5.5 (Pi 에서 실행) | 첫 샘플이 모두 0 인 이상을 보고하고 진단 1 · 2 를 실행함 (`e8d945c`), 기울이기 부호를 확인함 (`15702d3`), 1 단계 코드와 시험 28 개를 작성하고 (`9f43f12`) `FALL_ANGLE_DEG` 를 추가함 (`4d5846b`), 일부러 넣은 오류 17 개로 시험을 검사함. gyro bias · 가속도계 · 자이로 비교 · θ₀ · τ 의 사전등재와 기록 · 분석 스크립트를 작성하고 계산함 (`8411aba`…`28580b5`). ③ · ④ 측정은 학생이 실행함. τ 결과는 승인 전임. 에이전트 오류: 「앞」 을 정의하지 않고 물음 (학생의 질문으로 드러남), 먼저 닿는 부품을 프레임이 아닌 것으로 잘못 이해함 (학생이 바로잡음), 프로세스 확인 명령이 자기 자신을 찾아 첫 ① 실행이 센서를 읽기 전에 중단됨, 로그 행 수를 `n=9` 로 잘못 표시한 뒤 1000 행으로 정정함. 6 번 자세가 흔들렸을 수 있다는 점은 학생이 계산 전에 알림 | `직접 센서 raw 데이터, 설정 환경 값을 실측하며 값의 차이를 검토하여 방향을 제시함.` | `docs/meeting-notes/2026-11-30-0358-imu-calibration-stage1.md` |
