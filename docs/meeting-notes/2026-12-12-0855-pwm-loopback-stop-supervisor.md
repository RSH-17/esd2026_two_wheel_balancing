# 회의록: 2 단계 PWM 루프백 · 구동 모듈 (LgpioDrive) · 정지 감시 프로세스

**Date**: 2026-12-12 · **세션**: [08:55]–[10:31] · **Status**: Draft
**작성**: 에이전트 (Claude Code · Opus 5.5, Pi 에서 실행, 세션 종료 시 작성) · **검토**: 류시현 [HH:MM — 학생이 채움]
**직전 회의록**: `docs/meeting-notes/2026-12-11-0346-power-switch-and-fuse-exception.md`

> Pi 에서 진행함. **MDD3A · 모터 배터리 미연결** (류시현 확인 09:02, 런마다 스크립트가 다시 물음). GPIO 를 쓰는 측정은 모두 류시현이 실행함. 에이전트는 GPIO 줄 정보 읽기 (읽기 전용) 만 함.
> 실험 기록: `logs/experiments/2026-12-12-pwm-loopback.md` · `logs/experiments/2026-12-12-stop-supervisor.md` (수치의 원본은 이 두 파일)

## 진행

### [08:55]–[08:57] 세션 시작 — 계획 보고 (P1)
- `session_start_time: 2026-12-12 08:55 KST` · `git pull` 최신 (훅 정상). handoff 이후 커밋 `e6b17a0` · `f29e42c` (기록만) 확인
- 확인 (읽기 전용): `python3-lgpio` 0.2.0.0, GPIO 5 · 6 · 12 · 13 · 16 · 18 · 19 · 26 사용자 없음, 사용자 그룹 `gpio` 소속
- 학생이 배선을 알림: GPIO12 → GPIO5 · GPIO13 → GPIO6 · GPIO18 → GPIO16 · GPIO19 → GPIO26, 각 1 kΩ
- 보고한 계획: `LgpioDrive` · 가짜 GPIO 시험 · 측정 도구 작성 → 사전등재 → T0–T6 + 멀티미터 (학생 실행) → 결과 보고. 기준은 11-30 의 2 단계 기준
- 에이전트 오류: 이때 `get_module_version()` 이 문자열을 돌려주는 오류를 보고도 코드에 반영하지 않음 (09:18 에 드러남)

### [09:00]–[09:02] handoff 미결 질문 · 결정 · 승인 (P2–P4)
- 미결 11 건을 추천과 함께 설명함. 학생 결정: 스위치 사용 조건은 에이전트 추천대로, DC 전원 장치 대여 불가, `vbat` 은 배터리 사용 시 멀티미터 (09:01)
- 시작 조건 2 건 (MDD3A 입력 분리 · 모터 배터리 분리, 1 kΩ 직렬 · 입력 핀에 다른 연결 없음) 확인과 루프백 진행 승인 (09:02)

### [09:02]–[09:13] 코드 · 사전등재 (`cb94a0f` · `af25633`)
- `LgpioDrive`: 1 kHz 소프트웨어 PWM, 모든 핀에 0 % PWM 유지 (lgpio 스레드 수면 방지), 평소 정지 0 %, 방향 전환은 이전 핀 PWM 끔 → LOW → 0 % 후 새 핀, 비상 정지는 PWM 끔 → LOW 후 잠금
- 가짜 GPIO 시험 12/12, 정지 순서를 깨뜨린 변형 2 개를 시험이 잡음. `loopback.py selftest` 11/11
- 사전등재 `2026-12-12-pwm-loopback.md`

### [09:18] ⚠ 사고 — `scout` 시작 직후 중단 (P5)
- 경과: 시작 조건 5/5 → meta 작성 중 `hex(lg.get_module_version())` 에서 `TypeError` (설치판은 `'lgpio.py_0.2.0.0'` 문자열) → `gpiochip_open` 전에 끝나 핀 조작 없음
- 가짜 lgpio 로 전체 경로를 돌려 측정 버그 1 건을 더 찾음: T5 폴링이 시각을 쓰기 전에 읽어 전환 직후 HIGH 를 놓침 (그대로면 20/20 FAIL). `f4b2126`

### [09:27]–[09:33] ⚠ 사고 — `scout` 무효 · 원인 2 건 (P6–P7)
- 첫 이상 (시간순): T1 활성 핀 20 곳 모두 주기 0 개 (CSV 헤더뿐). T3 · T5 는 돌았으나 끝에 한 번에 저장하는 구조라 결과 손실. T4 의 시행 정리 (`close()` 안 두 번째 `estop()`) 에서 `bad PWM micros` 로 중단. 첫 `estop()` 은 성공, LOW 쓰기 4 개 실행됨
- lg master 소스를 web-fetch 하위 에이전트로 읽음 (설치판과 같은지 미확인): ① 꺼진 PWM 을 다시 끄면 `LG_BAD_PWM_MICROS` ② alert 타임스탬프는 커널 monotonic 그대로 (Python 문서의 「since the epoch」 와 다름) → 제 코드가 epoch 시각으로 창을 자름 (가설). T1 쉬는 핀 판정이 측정 실패에도 PASS 가 되는 점 (§5-4) 도 보고함
- 수정 계획 승인 (09:31): -86 을 「이미 꺼짐」 으로 · T1 창 monotonic · 엣지 총수 · 두 시계 기록 · 엣지 0 이면 실패 · 시험별 중간 저장. 보정한 가짜 lgpio 로 T4n 정리의 두 번째 끄기 버그도 찾음 (`e1550ad`)
- 에이전트 오류: 실험 기록에 「09:25–09:26 경」 이라는 추정 시각을 씀 → 파일 시각으로 고침 (`2ebf473`, §1-2)

### [09:35]–[09:37] ⚠ 사고 — `scout2` T4 에서 다시 중단 (P8)
- 중간 저장으로 T0–T5 결과가 남음. T1 엣지 총수 22 502 → 시계 가설 확정. T1 15/16, T3 20/20, T5 19/20 (1 회 20.089 ms)
- 원인: `lgpio.error` 의 `str()` 이 따옴표 붙은 `repr` 이라 비교가 늘 거짓. 실제 예외 객체로 재현함. **수정을 가짜 lgpio 로만 검증했기 때문에 놓침 (§5-8)**. `.value` 비교로 고치고 실제 예외 객체 시험 추가, 이전 코드에서 FAIL 확인 (`53fb41f`)
- 탐색 결과가 T1 · T5 에서 기준 미달 → 확증하지 않음 (§4-2). 다음 선택지를 추천과 함께 보고

### [09:38]–[09:52] `scout3` · 멀티미터 · `kill-scout` (P9–P15)
- `scout3` (09:38:31–09:39:45): T0 · 주파수 · T3 20/20 · T4 20/20 · T4n 10/20 HIGH 잔류 (전제 성립) 충족, T1 11/16 · T2 3/4 · T5 18/20 (20.08 · 20.03 ms) 미달. 듀티 편향 핀별 +2.2 ~ +4.3 %p
- 멀티미터: 헤더 32 번에 점퍼가 꽂혀 GPIO12 쪽 저항 다리로 측정 위치 변경 (학생 09:39 · 09:41). `meter` 가 프로브 위치를 입력받도록 고침 (`64f452c`) — 에이전트가 소규모 편집으로 보고 명시 승인 없이 진행함. `meter-1` 15/15, GPIO12 듀티 +1.55 ~ +1.70 %p (독립 측정)
- `kill scout` 는 첫 런과 이름이 겹쳐 스크립트가 막음 (P14, 에이전트가 이름을 잘못 줌) → `kill-scout`: 4/10, 6 회는 500 ms 내내 HIGH

### [09:53]–[10:00] T6 대책 계획 · 구현 (P16–P17, `c5b7a33` · `3e4534d`)
- 계획 승인 (09:54): 감시 프로세스 (자식 종료 시 · 하트비트 50 ms 끊김 시 네 핀 LOW), 드라이버 하트비트 · SIGTERM → `SystemExit`
- 감시 시험 6/6 · 드라이버 16/16, 양성 대조 (LOW 를 빼면 · 멈춤 감지를 끄면 FAIL). 사전등재 `2026-12-12-stop-supervisor.md`

### [10:02]–[10:13] S1 · S2 탐색, ⚠ 설계 결함 (P18–P20, `fd4b958`)
- `sup-kill-scout` 10/10. `sup-term-scout` 판정 10/10 이나 원인이 모두 「heartbeat timeout」 rc −9 — 비상 정지 후 정상 종료가 50 ms 를 넘어 감시 프로세스가 죽임 (로그 손실 위험)
- 수정 승인 (10:06): 비상 정지 후 `s` 신호, 5 s 상한, 재무장. 시험 26/26, 양성 대조 확인. 기준은 바꾸지 않고 관찰 항목 추가

### [10:17]–[10:29] 탐색 재실행 · 확증 (P21–P26)
- scout2: S2 10/10 (rc 143, 정지 → 종료 약 132 ms) · S1 10/10 · S3 10/10
- 확증 각 3 회 모두 10/10 (아래 측정). S3 의 실제 순서는 1 → 3 → 2 (실행 실수, 류시현 확인 12-12 10:38)

### [10:30]–[10:31] 실험 기록 문서화 (P27, `772597b`) · 세션 종료 (P28)

## 측정

**정합 축 (감시 실험)**: GPIO12 50 % · 무작위 위상 · 런당 10 회 · 500 ms 관찰 — baseline `kill-scout` 와 같음
**실제 적용값**: PWM 1000 Hz · `MOTOR_MAX_DUTY` 0.6 · 쓰기 200 Hz · lgpio 0.2.0.0 · 런별 git SHA · 시작 조건 답 (각 `-meta.json`). 배터리 미연결 (`vbat` 해당 없음)
**로그 무결성**: `check_log.py --rate 1000` — `scout3` T1 주기 CSV 20/20 PASS (`scout` 의 빈 CSV 20 개는 무효로 남김)

| 조건 | rep | 통과 | 마지막 HIGH 최대 [ms] | 로그 |
|---|---|---|---|---|
| baseline (감시 없음, kill −9) | scout | 4/10 | 499.99 | `kill-scout-*` |
| S1 SIGKILL | 1 · 2 · 3 | 10 · 10 · 10 | 3.677 · 4.024 · 2.983 | `sup-kill-{1,2,3}-*` |
| S2 SIGTERM | 1 · 2 · 3 | 10 · 10 · 10 | 0.486 · 0.332 · 0.348 | `sup-term-{1,2,3}-*` |
| S3 SIGSTOP | 1 · 2 · 3 | 10 · 10 · 10 | 52.710 · 52.707 · 52.980 | `sup-stop-{1,2,3}-*` |

| 조건 | n | 마지막 HIGH 최대 (mean ± sd) | baseline 대비 |
|---|---|---|---|
| S1 SIGKILL | 3 | 3.561 ± 0.530 ms | HIGH 잔류 6/10 → 0/30 |
| S2 SIGTERM | 3 | 0.389 ± 0.085 ms | — |
| S3 SIGSTOP | 3 | 52.799 ± 0.157 ms | — |

**판정**: 감시 실험은 사전등재 기준 (100 ms 안에 LOW, 10/10) 을 S1 · S2 · S3 모두 확증 3 회에서 충족함. 루프백 실험은 탐색만 함 — 평소 정지 · 비상 정지 · 주파수 · 멀티미터 충족, 듀티 · clamp · 방향 전환 미달 (상세는 실험 기록)

## 결정 / 미결

- **결정**: 스위치 사용 조건 — 바퀴를 띄운 · 매단 시험에만 로봇 부착형 사용, 바닥 시험 전 손에 드는 형태로 — 류시현 · [09:01]
- **결정**: DC 전원 장치 대여 불가 (전류 제한 장치 없음) — 류시현 · [09:01]
- **결정**: `vbat` 은 배터리 사용 시 런마다 멀티미터 측정 — 류시현 · [09:01]
- **결정**: 루프백 진행 (시작 조건 확인) [09:02] · 수정 계획 [09:31] · 탐색 데이터 수집 (scout3 → meter → kill) [09:38] · 멀티미터를 GPIO 쪽 저항 다리에서 측정 [09:41] · T6 대책 계획 요청 [09:53] · 승인 [09:54] · 감시 수정 [10:06] · 실험 기록 문서화 [10:30] — 모두 류시현
- **가정** (에이전트가 정함, 학생 확인 필요): u_l → M1 (GPIO 12 · 13), u_r → M2 (GPIO 18 · 19) · 방향 전환 방식 (이전 핀 LOW 후 새 핀) · 시험 듀티 50 % · 시행 수 (5 · 20 · 10) · T1 안정 0.25 s · 창 2 s · 하트비트 단위와 50 ms · 첫 하트비트 전 무제한 · 정지 후 종료 상한 5 s · 감시 프로세스가 SIGINT 무시 · `meter` 수정 (승인 없이 진행)
- **미결**: T1 듀티 편향 (+1.6 ~ +4.4 %p) · T5 의 가끔 20 ms 를 시연 전에 다룰지 — 류시현 · 에이전트 권고: 모터 시험을 막지 않으므로 시연 후
- **미결**: 바퀴를 띄운 모터 시험 계획 — 류시현 승인 대기
- **미결 (이전부터)**: 11-30 의 ⓐ · ⓑ · 노트북 훅 · ROS 2 필수 여부 · 엔코더 없이 위치 drift · 규칙 개정 후보 · 비어 있는 검토 기록

## 프롬프트 기록

| # | 시각 (`prompt_time`) | 프롬프트 (원문) |
|---|---|---|
| P1 | [08:57] | (붙여 넣은 내용 — 부록 A-1) 현재 위 내용 대로 1k옴의 저항과 함께 연결해둔 상태야. 위 내용 바탕으로 루프백 제어 계획을 세워봐 |
| P2 | [09:00] | handoff 남은 질문 말해봐 |
| P3 | [09:01] | 2번은 그대로 하고, 3번은 대여 불가, 4번은 배터리 사용 시 멀티미터 측정 |
| P4 | [09:02] | 둘 다 맞아. 루프백 진행해 |
| P5 | [09:18] | (붙여 넣은 출력만 — 부록 A-2) |
| P6 | [09:27] | (붙여 넣은 출력만 — 부록 A-3) |
| P7 | [09:31] | 수정 계획대로 진행해 |
| P8 | [09:35] | (붙여 넣은 출력만 — 부록 A-4) |
| P9 | [09:38] | 1번으로 진행해 |
| P10 | [09:39] | 현재 암수 전퍼선으로 막혀있어서 멀티미터를 실제로 측정못해 |
| P11 | [09:41] | 저항 GPIO쪽은 프로브 가능 |
| P12 | [09:42] | (붙여 넣은 출력만 — 부록 A-5) |
| P13 | [09:50] | (붙여 넣은 출력만 — 부록 A-6) |
| P14 | [09:52] | ryu@rpi:~/esd2026_two_wheel_balancing$ python3 tools/loopback.py kill scout<br>scout: files already exist in /home/ryu/esd2026_two_wheel_balancing/logs/runs/2026-12-12-pwm-loopback; pick a new name (nothing is overwritten). |
| P15 | [09:52] | (붙여 넣은 출력만 — 부록 A-7) |
| P16 | [09:53] | 1번 계획 세워봐 |
| P17 | [09:54] | 계획대로 진행해 |
| P18 | [10:02] | (붙여 넣은 출력만 — 부록 A-8) |
| P19 | [10:04] | (붙여 넣은 출력만 — 부록 A-9) |
| P20 | [10:06] | 수정 계획대로 진행해 |
| P21 | [10:17] | (붙여 넣은 출력만 — 부록 A-10) |
| P22 | [10:20] | (붙여 넣은 출력만 — 부록 A-11) |
| P23 | [10:21] | (붙여 넣은 출력만 — 부록 A-12) |
| P24 | [10:24] | (붙여 넣은 출력만 — 부록 A-13) |
| P25 | [10:26] | (붙여 넣은 출력만 — 부록 A-14) |
| P26 | [10:29] | (붙여 넣은 출력만 — 부록 A-15) |
| P27 | [10:30] | 1번으로 진행해 |
| P28 | [10:31] | /session-close |

- 대화 요약 (compaction) 은 없었고 프롬프트 28 개를 모두 옮김. 붙여 넣은 터미널 출력은 길어서 표에는 번호만 두고 전문을 부록 A 에 원문 그대로 둠
- [09:29] 에 `prompt_time` 훅이 한 번 더 찍혔으나 학생 입력이 아니라 하위 에이전트 (lgpio 소스 조회) 의 보고가 도착한 것이어서 프롬프트에서 뺌
- P28 뒤에 자동으로 들어온 종료 절차 문구는 학생이 입력한 것이 아니어서 뺌. 측정 스크립트의 시작 조건 질문에 답한 내용은 이 대화에 입력한 것이 아니며, 답과 시각이 런마다 `-meta.json` 에 있음

## 논의 흐름

### ① 루프백 배선을 먼저 갖추고 계획을 요청함 (P1, [08:57], 제안: 학생)
- **에이전트 응답 요지**: 학생이 이미 연결한 배선 (출력 4 → 1 kΩ → 입력 4) 을 그대로 써서 T0–T6 · 멀티미터 계획을 세움
- **이 프롬프트가 없었다면**: handoff 대로 배선 표를 에이전트가 정하고 학생이 그 뒤에 연결했을 것 — 배선 결정이 한 번 더 오갔을 것

### ② 탐색 데이터를 모두 모은 뒤 결정 (P9, [09:38], 제안: 에이전트 · 결정: 학생)
- **에이전트 응답 요지**: T1 · T5 미달이 나온 뒤 원인 추적 대신 T4 · 멀티미터 · T6 을 먼저 재자고 추천함
- **이 프롬프트가 없었다면**: T5 의 20 ms 추적부터 했을 수 있고, 모터 안전에 직결되는 T6 의 HIGH 잔류 (6/10) 를 이 세션에서 발견하지 못했을 것

### ③ 멀티미터 측정 위치 (P10–P11, [09:39]–[09:41], 제안: 학생)
- **에이전트 응답 요지**: 헤더 핀이 막힌 것을 듣고 같은 노드인 GPIO 쪽 저항 다리를 제안하고, GPIO5 쪽은 분압되어 쓰지 말라고 알림. 측정 위치를 로그에 남기도록 도구를 고침
- **이 프롬프트가 없었다면**: 학생이 측정을 못 하거나 다른 지점 (예: 입력 쪽) 을 재서 약 2 % 낮은 값이 기록됐을 수 있음

### ④ T6 대책을 먼저 (P16–P17, [09:53]–[09:54], 제안: 에이전트 · 결정: 학생)
- **에이전트 응답 요지**: 감시 프로세스 설계를 계획으로 보고하고 승인 후 구현, S1–S3 사전등재
- **이 프롬프트가 없었다면**: 프로세스가 죽으면 모터가 한 방향 최고 속도로 남을 수 있는 상태로 모터 시험 계획에 들어갔을 것

## 규칙 개정 후보
- 수정을 가짜 (mock) 로만 검증해 실제 `lgpio.error` 의 문자열 형식 차이를 놓쳐 같은 중단이 재발함 → 「외부 라이브러리의 예외 · 반환 형식에 기대는 수정은 실제 객체로 시험한 뒤에 실행을 요청함」 (§5-8 보강 후보)
- 세션 초반 API 확인에서 `get_module_version()` 의 타입 오류를 보고도 코드에 반영하지 않아 첫 실행이 중단됨 → 「탐색 중 본 오류 · 예상 밖의 반환은 그 자리에서 기록하고, 그 API 를 쓰는 코드를 쓰기 전에 다시 확인함」
- 결과를 끝에 한 번에 저장해 중단 시 T3 · T5 결과를 잃음 → 「여러 시험을 한 런에서 하는 도구는 시험마다 저장함」

## 다음 할 일 · 관련 커밋
- [ ] 류시현: 이 회의록 · 실험 기록 2 건 검토 (판정 문장 · 가설 표시 · S3 실행 순서), `ai-usage.md` 검토 범위 채우기
- [ ] 바퀴를 띄운 모터 시험 계획 승인받기 (감시 프로세스 사용 · `pi_loop` 연결 포함)
- `cb94a0f` — LgpioDrive · 가짜 GPIO 시험 · 루프백 도구 / `af25633` — 루프백 사전등재
- `f4b2126` · `e1550ad` · `2ebf473` · `53fb41f` · `64f452c` — 도구 · 드라이버 수정, 기록 정정
- `1c50e15` · `8903b8c` · `d9567ff` — 루프백 원본 로그
- `c5b7a33` · `3e4534d` · `fd4b958` — 감시 프로세스 · 사전등재 · 정지 신호 수정
- `ea24237` · `02076c9` · `bdfc5db` · `0367bdf` · `409a525` · `c34582c` · `bd853ed` · `f31cb13` — 감시 실험 원본 로그
- `772597b` — 실험 기록 2 건 결과

## 부록 A — 붙여 넣은 출력 원문

### A-1 (P1 앞부분)
```
GPIO12(M1A) -> GPIO5
GPIO13(M1B) -> GPIO6
GPIO18(M2A) -> GPIO16
GPIO19(M2B) -> GPIO26
```

### A-2 (P5)
```
Traceback (most recent call last):
  File "/home/ryu/esd2026_two_wheel_balancing/tools/loopback.py", line 725, in <module>
    sys.exit(main(sys.argv[1:]))
             ^^^^^^^^^^^^^^^^^^
  File "/home/ryu/esd2026_two_wheel_balancing/tools/loopback.py", line 719, in main
    return {"run": cmd_run, "kill": cmd_kill, "meter": cmd_meter}[argv[0]](name)
           ^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
  File "/home/ryu/esd2026_two_wheel_balancing/tools/loopback.py", line 418, in cmd_run
    "lgpio_module_version": hex(lg.get_module_version()),
                            ^^^^^^^^^^^^^^^^^^^^^^^^^^^^
TypeError: 'str' object cannot be interpreted as an integer
```

### A-3 (P6)
```
Already up to date.
Start conditions (AGENTS.md 4-8). Answer y only if you checked it now.
  MDD3A inputs are disconnected from GPIO 12/13/18/19? [y/N] y
  motor battery is disconnected? [y/N] y
  one 1 kOhm resistor in series on each of the 4 loopback lines? [y/N] y
  nothing else is connected to GPIO 5/6/16/26? [y/N] y
  no other program is using these GPIO pins? [y/N] y
T0 wiring ...
T1/T2 duty, frequency, clamp ...
T3 normal stop ...
T5 direction change ...
T4 estop ...
Traceback (most recent call last):
  File "/home/ryu/esd2026_two_wheel_balancing/tools/loopback.py", line 733, in <module>
    sys.exit(main(sys.argv[1:]))
             ^^^^^^^^^^^^^^^^^^
  File "/home/ryu/esd2026_two_wheel_balancing/tools/loopback.py", line 727, in main
    return {"run": cmd_run, "kill": cmd_kill, "meter": cmd_meter}[argv[0]](name)
           ^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
  File "/home/ryu/esd2026_two_wheel_balancing/tools/loopback.py", line 449, in cmd_run
    res["T4"] = t4_estop(lg, h)
                ^^^^^^^^^^^^^^^
  File "/home/ryu/esd2026_two_wheel_balancing/tools/loopback.py", line 381, in t4_estop
    d.close()
  File "/home/ryu/esd2026_two_wheel_balancing/src/control/drive.py", line 153, in close
    self.estop()
  File "/home/ryu/esd2026_two_wheel_balancing/src/control/drive.py", line 147, in estop
    raise RuntimeError(f"estop: {len(errors)} lgpio call(s) failed: {errors[0]!r}")
RuntimeError: estop: 4 lgpio call(s) failed: error('bad PWM micros')
```

### A-4 (P8)
```
Already up to date.
Start conditions (AGENTS.md 4-8). Answer y only if you checked it now.
  MDD3A inputs are disconnected from GPIO 12/13/18/19? [y/N] y
  motor battery is disconnected? [y/N] y
  one 1 kOhm resistor in series on each of the 4 loopback lines? [y/N] y
  nothing else is connected to GPIO 5/6/16/26? [y/N] y
  no other program is using these GPIO pins? [y/N] y
T0 wiring ...
T1/T2 duty, frequency, clamp ...
T3 normal stop ...
T5 direction change ...
T4 estop ...

ABORTED: RuntimeError("estop: 4 lgpio call(s) failed: error('bad PWM micros')"). Partial results saved to /home/ryu/esd2026_two_wheel_balancing/logs/runs/2026-12-12-pwm-loopback/scout2-result.json
Traceback (most recent call last):
  File "/home/ryu/esd2026_two_wheel_balancing/tools/loopback.py", line 782, in <module>
    sys.exit(main(sys.argv[1:]))
             ^^^^^^^^^^^^^^^^^^
  File "/home/ryu/esd2026_two_wheel_balancing/tools/loopback.py", line 776, in main
    return {"run": cmd_run, "kill": cmd_kill, "meter": cmd_meter}[argv[0]](name)
           ^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
  File "/home/ryu/esd2026_two_wheel_balancing/tools/loopback.py", line 444, in cmd_run
    return _run_stages(lg, out, name, meta, res)
           ^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
  File "/home/ryu/esd2026_two_wheel_balancing/tools/loopback.py", line 484, in _run_stages
    res["T4"] = t4_estop(lg, h)
                ^^^^^^^^^^^^^^^
  File "/home/ryu/esd2026_two_wheel_balancing/tools/loopback.py", line 392, in t4_estop
    d.close()
  File "/home/ryu/esd2026_two_wheel_balancing/src/control/drive.py", line 162, in close
    self.estop()
  File "/home/ryu/esd2026_two_wheel_balancing/src/control/drive.py", line 149, in estop
    raise RuntimeError(f"estop: {len(errors)} lgpio call(s) failed: {errors[0]!r}")
RuntimeError: estop: 4 lgpio call(s) failed: error('bad PWM micros')
```

### A-5 (P12)
```
== scout3 summary ==
  T0: True
  T1_premise: True
  T1_active_pass: 11/16
  T1_idle_pass: 24/24
  T2_clamp_pass: 3/4
  check_log_pass: 20/20
  T3: 20/20
  T5: 18/20
  T4: 20/20
  T4n_stuck_high: 10/20
  T4n_premise: True
  all_pass: False

  T1 alert events per input (all, before windowing):
   GPIO5: total 22500 first 2673115102334 last 2694166724949
   GPIO6: total 22500 first 2682516102438 last 2696517698472
   GPIO16: total 22500 first 2673115086205 last 2694166694800
   GPIO26: total 22500 first 2682516084308 last 2696517692935
   window lo..hi 2671013699980..2696517025453 clocks at start {'monotonic_ns': 2670763689072, 'time_ns': 1797035911780304452}

  T1/T2 active pins: cond out  exp%  mean%  p99err  max_err  f[Hz]  periods lost
         p10  12  10.0  12.82   3.86   10.59  999.98  1999   0 PASS
         p10  18  10.0  13.56   4.88   11.79 1000.00  1999   0 PASS
         p30  12  30.0  32.09   3.67    8.36 1000.01  1999   0 PASS
         p30  18  30.0  33.45   4.38    9.11 1000.01  1999   0 PASS
         p50  12  50.0  52.64   3.77    8.56  999.98  1999   0 PASS
         p50  18  50.0  53.49   4.44    9.29 1000.00  1999   0 PASS
         p60  12  60.0  61.51   3.69    8.50 1000.04  2000   0 PASS
         p60  18  60.0  63.76   4.75    9.12 1000.01  2000   0 PASS
         n10  13  10.0  13.39   4.64   21.16 1000.01  1999   0 PASS
         n10  19  10.0  14.19   5.44   15.97 1000.01  1999   0 FAIL
         n30  13  30.0  33.39   6.34   10.69 1000.00  1999   0 FAIL
         n30  19  30.0  34.14   5.39    8.30 1000.00  1999   0 FAIL
         n50  13  50.0  53.64   4.35   10.03  999.98  1999   0 PASS
         n50  19  50.0  54.36   4.93   10.59 1000.00  1999   0 PASS
         n60  13  60.0  63.72   5.15    8.66  999.98  1999   0 FAIL
         n60  19  60.0  64.41   5.34    6.93 1000.00  1999   0 FAIL
   clamp_p70  12  60.0  61.75   3.99    9.97  999.99  1999   0 PASS
   clamp_p70  18  60.0  63.60   5.27   10.71 1000.01  1999   0 FAIL
   clamp_n70  13  60.0  63.52   4.21    7.40 1000.00  1999   0 PASS
   clamp_n70  19  60.0  64.34   4.87    8.05 1000.00  1999   0 PASS
  idle pins with edges or HIGH: 0

  check_log.py output (full):
   PASS  /home/ryu/esd2026_two_wheel_balancing/logs/runs/2026-12-12-pwm-loopback/scout3-t1-p10-gpio12.csv: n=1999 duration=1.998s expected=1999 mean_rate=999.98Hz max_gap=1.1ms tick=yes
   PASS  /home/ryu/esd2026_two_wheel_balancing/logs/runs/2026-12-12-pwm-loopback/scout3-t1-p10-gpio18.csv: n=1999 duration=1.998s expected=1999 mean_rate=1000.00Hz max_gap=1.1ms tick=yes
   PASS  /home/ryu/esd2026_two_wheel_balancing/logs/runs/2026-12-12-pwm-loopback/scout3-t1-p30-gpio12.csv: n=1999 duration=1.998s expected=1999 mean_rate=1000.01Hz max_gap=1.1ms tick=yes
   PASS  /home/ryu/esd2026_two_wheel_balancing/logs/runs/2026-12-12-pwm-loopback/scout3-t1-p30-gpio18.csv: n=1999 duration=1.998s expected=1999 mean_rate=1000.01Hz max_gap=1.1ms tick=yes
   PASS  /home/ryu/esd2026_two_wheel_balancing/logs/runs/2026-12-12-pwm-loopback/scout3-t1-p50-gpio12.csv: n=1999 duration=1.998s expected=1999 mean_rate=999.98Hz max_gap=1.1ms tick=yes
   PASS  /home/ryu/esd2026_two_wheel_balancing/logs/runs/2026-12-12-pwm-loopback/scout3-t1-p50-gpio18.csv: n=1999 duration=1.998s expected=1999 mean_rate=1000.00Hz max_gap=1.1ms tick=yes
   PASS  /home/ryu/esd2026_two_wheel_balancing/logs/runs/2026-12-12-pwm-loopback/scout3-t1-p60-gpio12.csv: n=2000 duration=1.999s expected=2000 mean_rate=1000.04Hz max_gap=1.1ms tick=yes
   PASS  /home/ryu/esd2026_two_wheel_balancing/logs/runs/2026-12-12-pwm-loopback/scout3-t1-p60-gpio18.csv: n=2000 duration=1.999s expected=2000 mean_rate=1000.01Hz max_gap=1.1ms tick=yes
   PASS  /home/ryu/esd2026_two_wheel_balancing/logs/runs/2026-12-12-pwm-loopback/scout3-t1-n10-gpio13.csv: n=1999 duration=1.998s expected=1999 mean_rate=1000.01Hz max_gap=1.1ms tick=yes
   PASS  /home/ryu/esd2026_two_wheel_balancing/logs/runs/2026-12-12-pwm-loopback/scout3-t1-n10-gpio19.csv: n=1999 duration=1.998s expected=1999 mean_rate=1000.01Hz max_gap=1.1ms tick=yes
   PASS  /home/ryu/esd2026_two_wheel_balancing/logs/runs/2026-12-12-pwm-loopback/scout3-t1-n30-gpio13.csv: n=1999 duration=1.998s expected=1999 mean_rate=1000.00Hz max_gap=1.1ms tick=yes
   PASS  /home/ryu/esd2026_two_wheel_balancing/logs/runs/2026-12-12-pwm-loopback/scout3-t1-n30-gpio19.csv: n=1999 duration=1.998s expected=1999 mean_rate=1000.00Hz max_gap=1.1ms tick=yes
   PASS  /home/ryu/esd2026_two_wheel_balancing/logs/runs/2026-12-12-pwm-loopback/scout3-t1-n50-gpio13.csv: n=1999 duration=1.998s expected=1999 mean_rate=999.98Hz max_gap=1.1ms tick=yes
   PASS  /home/ryu/esd2026_two_wheel_balancing/logs/runs/2026-12-12-pwm-loopback/scout3-t1-n50-gpio19.csv: n=1999 duration=1.998s expected=1999 mean_rate=1000.00Hz max_gap=1.1ms tick=yes
   PASS  /home/ryu/esd2026_two_wheel_balancing/logs/runs/2026-12-12-pwm-loopback/scout3-t1-n60-gpio13.csv: n=1999 duration=1.998s expected=1999 mean_rate=999.98Hz max_gap=1.1ms tick=yes
   PASS  /home/ryu/esd2026_two_wheel_balancing/logs/runs/2026-12-12-pwm-loopback/scout3-t1-n60-gpio19.csv: n=1999 duration=1.998s expected=1999 mean_rate=1000.00Hz max_gap=1.1ms tick=yes
   PASS  /home/ryu/esd2026_two_wheel_balancing/logs/runs/2026-12-12-pwm-loopback/scout3-t1-clamp_p70-gpio12.csv: n=1999 duration=1.998s expected=1999 mean_rate=999.99Hz max_gap=1.1ms tick=yes
   PASS  /home/ryu/esd2026_two_wheel_balancing/logs/runs/2026-12-12-pwm-loopback/scout3-t1-clamp_p70-gpio18.csv: n=1999 duration=1.998s expected=1999 mean_rate=1000.01Hz max_gap=1.1ms tick=yes
   PASS  /home/ryu/esd2026_two_wheel_balancing/logs/runs/2026-12-12-pwm-loopback/scout3-t1-clamp_n70-gpio13.csv: n=1999 duration=1.998s expected=1999 mean_rate=1000.00Hz max_gap=1.1ms tick=yes
   PASS  /home/ryu/esd2026_two_wheel_balancing/logs/runs/2026-12-12-pwm-loopback/scout3-t1-clamp_n70-gpio19.csv: n=1999 duration=1.998s expected=1999 mean_rate=1000.00Hz max_gap=1.1ms tick=yes

  T3: last_high_ms max 0.498 ms, read gap max 255.6 us

  T4: last_high_ms max 0.000 ms, read gap max 93.6 us

  T5: new_first_high_ms max 20.077 ms, read gap max 184.9 us, both-HIGH samples total 0
   FAIL {'motor': 1, 'old': 13, 'new': 12, 'trial': 1, 'pre_old_high': True, 'new_first_high_ms': 20.077495, 'old_last_high_ms': None, 'both_high_samples': 0, 'n': 10401, 'max_gap_us': 156.926, 'pass': False}
   FAIL {'motor': 2, 'old': 19, 'new': 18, 'trial': 4, 'pre_old_high': True, 'new_first_high_ms': 20.033807, 'old_last_high_ms': None, 'both_high_samples': 0, 'n': 10697, 'max_gap_us': 139.556, 'pass': False}

  T4n (PWM off without LOW): stuck HIGH 10/20 (premise needs >= 1: True)
exit 1
```

### A-6 (P13)
```
[cycle 1] GPIO12 static HIGH: multimeter reading [V]: 3.29
[cycle 1] GPIO12 at 0 %: reading [V]: 0.00
[cycle 1] GPIO12 at 10 %: reading [V]: 0.38
[cycle 1] GPIO12 at 30 %: reading [V]: 1.04
[cycle 1] GPIO12 at 50 %: reading [V]: 1.70
[cycle 1] GPIO12 at 60 %: reading [V]: 2.03
[cycle 2] GPIO12 static HIGH: multimeter reading [V]: 3.29
[cycle 2] GPIO12 at 0 %: reading [V]: 0.00
[cycle 2] GPIO12 at 10 %: reading [V]: 0.38
[cycle 2] GPIO12 at 30 %: reading [V]: 1.04
[cycle 2] GPIO12 at 50 %: reading [V]: 1.70
[cycle 2] GPIO12 at 60 %: reading [V]: 2.03
[cycle 3] GPIO12 static HIGH: multimeter reading [V]: 3.29
[cycle 3] GPIO12 at 0 %: reading [V]: 0.00
[cycle 3] GPIO12 at 10 %: reading [V]: 0.38
[cycle 3] GPIO12 at 30 %: reading [V]: 1.04
[cycle 3] GPIO12 at 50 %: reading [V]: 1.70
[cycle 3] GPIO12 at 60 %: reading [V]: 2.03

== meter-1 ==  duty  v_high  v  expected  err(%p of HIGH)
  c1 0.00 3.290 0.000 0.000 +0.00 PASS
  c1 0.10 3.290 0.380 0.329 +1.55 PASS
  c1 0.30 3.290 1.040 0.987 +1.61 PASS
  c1 0.50 3.290 1.700 1.645 +1.67 PASS
  c1 0.60 3.290 2.030 1.974 +1.70 PASS
  c2 0.00 3.290 0.000 0.000 +0.00 PASS
  c2 0.10 3.290 0.380 0.329 +1.55 PASS
  c2 0.30 3.290 1.040 0.987 +1.61 PASS
  c2 0.50 3.290 1.700 1.645 +1.67 PASS
  c2 0.60 3.290 2.030 1.974 +1.70 PASS
  c3 0.00 3.290 0.000 0.000 +0.00 PASS
  c3 0.10 3.290 0.380 0.329 +1.55 PASS
  c3 0.30 3.290 1.040 0.987 +1.61 PASS
  c3 0.50 3.290 1.700 1.645 +1.67 PASS
  c3 0.60 3.290 2.030 1.974 +1.70 PASS
meter: 15/15
exit 0
```

### A-7 (P15)
```
== kill-scout summary ==
  T6: 4/10
  final_high: 6/10
  premise_pwm_seen: True
   trial 0: final 1 high_frac 1.000 last_high 499.992 ms gap 56.4 us FAIL
   trial 1: final 1 high_frac 1.000 last_high 499.997 ms gap 95.7 us FAIL
   trial 2: final 0 high_frac 0.000 last_high 0.000 ms gap 74.3 us PASS
   trial 3: final 0 high_frac 0.000 last_high 0.000 ms gap 89.9 us PASS
   trial 4: final 1 high_frac 1.000 last_high 499.994 ms gap 110.4 us FAIL
   trial 5: final 1 high_frac 1.000 last_high 499.999 ms gap 60.4 us FAIL
   trial 6: final 1 high_frac 1.000 last_high 499.997 ms gap 99.9 us FAIL
   trial 7: final 1 high_frac 1.000 last_high 499.991 ms gap 63.1 us FAIL
   trial 8: final 0 high_frac 0.000 last_high 0.000 ms gap 91.4 us PASS
   trial 9: final 0 high_frac 0.000 last_high 0.000 ms gap 94.1 us PASS
  input after cleanup: 0
exit 1
```

### A-8 (P18)
```
== sup-kill-scout summary (supervisor, kill) ==
  S: 10/10
  final_high: 0/10
  premise_pwm_seen: True
  complete: True
   trial 0: final 0 high_frac 0.005 last_high 2.856 ms gap 230.2 us | sup: child exited, child rc -9, detect->LOW 0.3 ms PASS
   trial 1: final 0 high_frac 0.006 last_high 3.306 ms gap 134.4 us | sup: child exited, child rc -9, detect->LOW 0.313 ms PASS
   trial 2: final 0 high_frac 0.000 last_high 0.000 ms gap 119.3 us | sup: child exited, child rc -9, detect->LOW 0.31 ms PASS
   trial 3: final 0 high_frac 0.005 last_high 3.040 ms gap 139.8 us | sup: child exited, child rc -9, detect->LOW 0.307 ms PASS
   trial 4: final 0 high_frac 0.000 last_high 0.000 ms gap 274.1 us | sup: child exited, child rc -9, detect->LOW 0.323 ms PASS
   trial 5: final 0 high_frac 0.004 last_high 2.643 ms gap 169.4 us | sup: child exited, child rc -9, detect->LOW 0.353 ms PASS
   trial 6: final 0 high_frac 0.000 last_high 0.000 ms gap 169.4 us | sup: child exited, child rc -9, detect->LOW 0.349 ms PASS
   trial 7: final 0 high_frac 0.000 last_high 0.000 ms gap 125.2 us | sup: child exited, child rc -9, detect->LOW 0.312 ms PASS
   trial 8: final 0 high_frac 0.000 last_high 0.000 ms gap 106.1 us | sup: child exited, child rc -9, detect->LOW 0.344 ms PASS
   trial 9: final 0 high_frac 0.004 last_high 2.975 ms gap 121.6 us | sup: child exited, child rc -9, detect->LOW 0.351 ms PASS
  input after cleanup: 0
exit 0
```

### A-9 (P19)
```
== sup-term-scout summary (supervisor, term) ==
  S: 10/10
  final_high: 0/10
  premise_pwm_seen: True
  complete: True
   trial 0: final 0 high_frac 0.000 last_high 0.068 ms gap 157.5 us | sup: heartbeat timeout, child rc -9, detect->LOW 3.276 ms PASS
   trial 1: final 0 high_frac 0.000 last_high 0.313 ms gap 70.7 us | sup: heartbeat timeout, child rc -9, detect->LOW 3.194 ms PASS
   trial 2: final 0 high_frac 0.000 last_high 0.066 ms gap 118.9 us | sup: heartbeat timeout, child rc -9, detect->LOW 2.886 ms PASS
   trial 3: final 0 high_frac 0.000 last_high 0.232 ms gap 135.9 us | sup: heartbeat timeout, child rc -9, detect->LOW 2.833 ms PASS
   trial 4: final 0 high_frac 0.000 last_high 0.283 ms gap 218.5 us | sup: heartbeat timeout, child rc -9, detect->LOW 2.919 ms PASS
   trial 5: final 0 high_frac 0.000 last_high 0.241 ms gap 165.0 us | sup: heartbeat timeout, child rc -9, detect->LOW 2.903 ms PASS
   trial 6: final 0 high_frac 0.000 last_high 0.246 ms gap 75.6 us | sup: heartbeat timeout, child rc -9, detect->LOW 3.494 ms PASS
   trial 7: final 0 high_frac 0.000 last_high 0.342 ms gap 128.6 us | sup: heartbeat timeout, child rc -9, detect->LOW 2.856 ms PASS
   trial 8: final 0 high_frac 0.000 last_high 0.285 ms gap 108.9 us | sup: heartbeat timeout, child rc -9, detect->LOW 2.761 ms PASS
   trial 9: final 0 high_frac 0.000 last_high 0.000 ms gap 137.2 us | sup: heartbeat timeout, child rc -9, detect->LOW 3.678 ms PASS
  input after cleanup: 0
exit 0
```

### A-10 (P21)
```
== sup-term-scout2 summary (supervisor, term) ==
  S: 10/10
  final_high: 0/10
  premise_pwm_seen: True
  complete: True
   trial 0: final 0 high_frac 0.000 last_high 0.000 ms gap 170.9 us | sup: child exited, child rc 143, detect->LOW 0.333 ms, stop->exit 132.1 ms PASS
   trial 1: final 0 high_frac 0.001 last_high 0.440 ms gap 172.6 us | sup: child exited, child rc 143, detect->LOW 0.321 ms, stop->exit 132.3 ms PASS
   trial 2: final 0 high_frac 0.000 last_high 0.282 ms gap 168.9 us | sup: child exited, child rc 143, detect->LOW 0.376 ms, stop->exit 132.3 ms PASS
   trial 3: final 0 high_frac 0.000 last_high 0.000 ms gap 176.8 us | sup: child exited, child rc 143, detect->LOW 0.319 ms, stop->exit 132.3 ms PASS
   trial 4: final 0 high_frac 0.000 last_high 0.104 ms gap 145.7 us | sup: child exited, child rc 143, detect->LOW 0.367 ms, stop->exit 132.2 ms PASS
   trial 5: final 0 high_frac 0.000 last_high 0.000 ms gap 159.0 us | sup: child exited, child rc 143, detect->LOW 0.336 ms, stop->exit 132.2 ms PASS
   trial 6: final 0 high_frac 0.000 last_high 0.351 ms gap 121.0 us | sup: child exited, child rc 143, detect->LOW 0.372 ms, stop->exit 132.7 ms PASS
   trial 7: final 0 high_frac 0.000 last_high 0.170 ms gap 170.1 us | sup: child exited, child rc 143, detect->LOW 0.371 ms, stop->exit 131.9 ms PASS
   trial 8: final 0 high_frac 0.000 last_high 0.102 ms gap 141.8 us | sup: child exited, child rc 143, detect->LOW 0.343 ms, stop->exit 131.8 ms PASS
   trial 9: final 0 high_frac 0.000 last_high 0.300 ms gap 159.1 us | sup: child exited, child rc 143, detect->LOW 0.333 ms, stop->exit 132.0 ms PASS
  input after cleanup: 0
exit 0
```

### A-11 (P22)
```
== sup-kill-scout2 summary (supervisor, kill) ==
  S: 10/10
  final_high: 0/10
  premise_pwm_seen: True
  complete: True
   trial 0: final 0 high_frac 0.000 last_high 0.000 ms gap 170.5 us | sup: child exited, child rc -9, detect->LOW 0.324 ms, stop->exit None ms PASS
   trial 1: final 0 high_frac 0.000 last_high 0.000 ms gap 312.8 us | sup: child exited, child rc -9, detect->LOW 1.416 ms, stop->exit None ms PASS
   trial 2: final 0 high_frac 0.006 last_high 3.129 ms gap 215.0 us | sup: child exited, child rc -9, detect->LOW 0.32 ms, stop->exit None ms PASS
   trial 3: final 0 high_frac 0.005 last_high 3.079 ms gap 173.9 us | sup: child exited, child rc -9, detect->LOW 0.307 ms, stop->exit None ms PASS
   trial 4: final 0 high_frac 0.005 last_high 2.961 ms gap 149.7 us | sup: child exited, child rc -9, detect->LOW 0.309 ms, stop->exit None ms PASS
   trial 5: final 0 high_frac 0.000 last_high 0.000 ms gap 172.9 us | sup: child exited, child rc -9, detect->LOW 0.352 ms, stop->exit None ms PASS
   trial 6: final 0 high_frac 0.005 last_high 2.616 ms gap 85.1 us | sup: child exited, child rc -9, detect->LOW 0.324 ms, stop->exit None ms PASS
   trial 7: final 0 high_frac 0.000 last_high 0.000 ms gap 176.5 us | sup: child exited, child rc -9, detect->LOW 0.346 ms, stop->exit None ms PASS
   trial 8: final 0 high_frac 0.006 last_high 3.307 ms gap 146.3 us | sup: child exited, child rc -9, detect->LOW 0.317 ms, stop->exit None ms PASS
   trial 9: final 0 high_frac 0.007 last_high 3.688 ms gap 118.8 us | sup: child exited, child rc -9, detect->LOW 1.383 ms, stop->exit None ms PASS
  input after cleanup: 0
exit 0
```

### A-12 (P23)
```
== sup-stop-scout2 summary (supervisor, stop) ==
  S: 10/10
  final_high: 0/10
  premise_pwm_seen: True
  complete: True
   trial 0: final 0 high_frac 0.098 last_high 51.720 ms gap 144.3 us | sup: heartbeat timeout, child rc -9, detect->LOW 2.752 ms, stop->exit None ms PASS
   trial 1: final 0 high_frac 0.000 last_high 0.042 ms gap 144.9 us | sup: heartbeat timeout, child rc -9, detect->LOW 3.571 ms, stop->exit None ms PASS
   trial 2: final 0 high_frac 0.000 last_high 0.000 ms gap 85.2 us | sup: heartbeat timeout, child rc -9, detect->LOW 2.977 ms, stop->exit None ms PASS
   trial 3: final 0 high_frac 0.098 last_high 52.713 ms gap 162.1 us | sup: heartbeat timeout, child rc -9, detect->LOW 2.881 ms, stop->exit None ms PASS
   trial 4: final 0 high_frac 0.099 last_high 52.440 ms gap 156.7 us | sup: heartbeat timeout, child rc -9, detect->LOW 2.787 ms, stop->exit None ms PASS
   trial 5: final 0 high_frac 0.099 last_high 52.626 ms gap 116.7 us | sup: heartbeat timeout, child rc -9, detect->LOW 3.273 ms, stop->exit None ms PASS
   trial 6: final 0 high_frac 0.000 last_high 0.000 ms gap 214.9 us | sup: heartbeat timeout, child rc -9, detect->LOW 3.104 ms, stop->exit None ms PASS
   trial 7: final 0 high_frac 0.099 last_high 52.763 ms gap 151.7 us | sup: heartbeat timeout, child rc -9, detect->LOW 3.399 ms, stop->exit None ms PASS
   trial 8: final 0 high_frac 0.000 last_high 0.000 ms gap 127.5 us | sup: heartbeat timeout, child rc -9, detect->LOW 3.457 ms, stop->exit None ms PASS
   trial 9: final 0 high_frac 0.098 last_high 52.778 ms gap 125.9 us | sup: heartbeat timeout, child rc -9, detect->LOW 3.32 ms, stop->exit None ms PASS
  input after cleanup: 0
exit 0
```

### A-13 (P24)
```
== sup-kill-1 summary (supervisor, kill) ==
  S: 10/10
  final_high: 0/10
  premise_pwm_seen: True
  complete: True
   trial 0: final 0 high_frac 0.000 last_high 0.000 ms gap 79.3 us | sup: child exited, child rc -9, detect->LOW 0.31 ms, stop->exit None ms PASS
   trial 1: final 0 high_frac 0.007 last_high 3.677 ms gap 118.8 us | sup: child exited, child rc -9, detect->LOW 1.443 ms, stop->exit None ms PASS
   trial 2: final 0 high_frac 0.000 last_high 0.000 ms gap 119.2 us | sup: child exited, child rc -9, detect->LOW 0.308 ms, stop->exit None ms PASS
   trial 3: final 0 high_frac 0.005 last_high 3.103 ms gap 159.4 us | sup: child exited, child rc -9, detect->LOW 0.314 ms, stop->exit None ms PASS
   trial 4: final 0 high_frac 0.000 last_high 0.000 ms gap 157.4 us | sup: child exited, child rc -9, detect->LOW 0.314 ms, stop->exit None ms PASS
   trial 5: final 0 high_frac 0.000 last_high 0.000 ms gap 132.8 us | sup: child exited, child rc -9, detect->LOW 0.324 ms, stop->exit None ms PASS
   trial 6: final 0 high_frac 0.004 last_high 2.965 ms gap 123.3 us | sup: child exited, child rc -9, detect->LOW 0.389 ms, stop->exit None ms PASS
   trial 7: final 0 high_frac 0.005 last_high 2.620 ms gap 141.2 us | sup: child exited, child rc -9, detect->LOW 0.34 ms, stop->exit None ms PASS
   trial 8: final 0 high_frac 0.000 last_high 0.000 ms gap 167.5 us | sup: child exited, child rc -9, detect->LOW 1.41 ms, stop->exit None ms PASS
   trial 9: final 0 high_frac 0.005 last_high 2.946 ms gap 76.8 us | sup: child exited, child rc -9, detect->LOW 0.357 ms, stop->exit None ms PASS
  input after cleanup: 0
exit 0

== sup-kill-2 summary (supervisor, kill) ==
  S: 10/10
  final_high: 0/10
  premise_pwm_seen: True
  complete: True
   trial 0: final 0 high_frac 0.007 last_high 4.024 ms gap 141.4 us | sup: child exited, child rc -9, detect->LOW 1.438 ms, stop->exit None ms PASS
   trial 1: final 0 high_frac 0.000 last_high 0.000 ms gap 263.8 us | sup: child exited, child rc -9, detect->LOW 0.307 ms, stop->exit None ms PASS
   trial 2: final 0 high_frac 0.000 last_high 0.000 ms gap 158.9 us | sup: child exited, child rc -9, detect->LOW 0.347 ms, stop->exit None ms PASS
   trial 3: final 0 high_frac 0.000 last_high 0.000 ms gap 137.3 us | sup: child exited, child rc -9, detect->LOW 0.333 ms, stop->exit None ms PASS
   trial 4: final 0 high_frac 0.005 last_high 2.713 ms gap 158.2 us | sup: child exited, child rc -9, detect->LOW 0.347 ms, stop->exit None ms PASS
   trial 5: final 0 high_frac 0.000 last_high 0.000 ms gap 136.4 us | sup: child exited, child rc -9, detect->LOW 0.344 ms, stop->exit None ms PASS
   trial 6: final 0 high_frac 0.000 last_high 0.000 ms gap 104.4 us | sup: child exited, child rc -9, detect->LOW 0.352 ms, stop->exit None ms PASS
   trial 7: final 0 high_frac 0.005 last_high 2.672 ms gap 180.0 us | sup: child exited, child rc -9, detect->LOW 0.318 ms, stop->exit None ms PASS
   trial 8: final 0 high_frac 0.000 last_high 0.000 ms gap 246.0 us | sup: child exited, child rc -9, detect->LOW 1.413 ms, stop->exit None ms PASS
   trial 9: final 0 high_frac 0.000 last_high 0.000 ms gap 68.3 us | sup: child exited, child rc -9, detect->LOW 1.417 ms, stop->exit None ms PASS
  input after cleanup: 0
exit 0


== sup-kill-3 summary (supervisor, kill) ==
  S: 10/10
  final_high: 0/10
  premise_pwm_seen: True
  complete: True
   trial 0: final 0 high_frac 0.000 last_high 0.000 ms gap 2316.2 us | sup: child exited, child rc -9, detect->LOW 0.317 ms, stop->exit None ms PASS
   trial 1: final 0 high_frac 0.005 last_high 2.620 ms gap 133.8 us | sup: child exited, child rc -9, detect->LOW 0.319 ms, stop->exit None ms PASS
   trial 2: final 0 high_frac 0.000 last_high 0.000 ms gap 137.9 us | sup: child exited, child rc -9, detect->LOW 0.307 ms, stop->exit None ms PASS
   trial 3: final 0 high_frac 0.000 last_high 0.000 ms gap 156.9 us | sup: child exited, child rc -9, detect->LOW 0.314 ms, stop->exit None ms PASS
   trial 4: final 0 high_frac 0.000 last_high 0.000 ms gap 156.0 us | sup: child exited, child rc -9, detect->LOW 0.363 ms, stop->exit None ms PASS
   trial 5: final 0 high_frac 0.005 last_high 2.925 ms gap 155.1 us | sup: child exited, child rc -9, detect->LOW 0.324 ms, stop->exit None ms PASS
   trial 6: final 0 high_frac 0.000 last_high 0.000 ms gap 149.1 us | sup: child exited, child rc -9, detect->LOW 0.317 ms, stop->exit None ms PASS
   trial 7: final 0 high_frac 0.005 last_high 2.983 ms gap 118.7 us | sup: child exited, child rc -9, detect->LOW 0.304 ms, stop->exit None ms PASS
   trial 8: final 0 high_frac 0.000 last_high 0.000 ms gap 124.4 us | sup: child exited, child rc -9, detect->LOW 1.481 ms, stop->exit None ms PASS
   trial 9: final 0 high_frac 0.004 last_high 2.549 ms gap 131.9 us | sup: child exited, child rc -9, detect->LOW 0.328 ms, stop->exit None ms PASS
  input after cleanup: 0
exit 0
```

### A-14 (P25)
```
== sup-term-1 summary (supervisor, term) ==
  S: 10/10
  final_high: 0/10
  premise_pwm_seen: True
  complete: True
   trial 0: final 0 high_frac 0.000 last_high 0.294 ms gap 146.8 us | sup: child exited, child rc 143, detect->LOW 0.367 ms, stop->exit 132.3 ms PASS
   trial 1: final 0 high_frac 0.000 last_high 0.000 ms gap 146.8 us | sup: child exited, child rc 143, detect->LOW 1.431 ms, stop->exit 132.0 ms PASS
   trial 2: final 0 high_frac 0.000 last_high 0.320 ms gap 155.3 us | sup: child exited, child rc 143, detect->LOW 0.343 ms, stop->exit 132.1 ms PASS
   trial 3: final 0 high_frac 0.000 last_high 0.212 ms gap 154.5 us | sup: child exited, child rc 143, detect->LOW 0.323 ms, stop->exit 132.7 ms PASS
   trial 4: final 0 high_frac 0.001 last_high 0.486 ms gap 161.0 us | sup: child exited, child rc 143, detect->LOW 0.331 ms, stop->exit 132.2 ms PASS
   trial 5: final 0 high_frac 0.000 last_high 0.291 ms gap 132.3 us | sup: child exited, child rc 143, detect->LOW 0.368 ms, stop->exit 133.4 ms PASS
   trial 6: final 0 high_frac 0.000 last_high 0.300 ms gap 157.3 us | sup: child exited, child rc 143, detect->LOW 0.384 ms, stop->exit 132.8 ms PASS
   trial 7: final 0 high_frac 0.000 last_high 0.284 ms gap 143.9 us | sup: child exited, child rc 143, detect->LOW 0.357 ms, stop->exit 132.2 ms PASS
   trial 8: final 0 high_frac 0.000 last_high 0.321 ms gap 360.4 us | sup: child exited, child rc 143, detect->LOW 0.369 ms, stop->exit 132.3 ms PASS
   trial 9: final 0 high_frac 0.000 last_high 0.339 ms gap 226.4 us | sup: child exited, child rc 143, detect->LOW 0.328 ms, stop->exit 132.8 ms PASS
  input after cleanup: 0
exit 0

== sup-term-2 summary (supervisor, term) ==
  S: 10/10
  final_high: 0/10
  premise_pwm_seen: True
  complete: True
   trial 0: final 0 high_frac 0.000 last_high 0.000 ms gap 333.2 us | sup: child exited, child rc 143, detect->LOW 0.335 ms, stop->exit 132.3 ms PASS
   trial 1: final 0 high_frac 0.000 last_high 0.288 ms gap 157.1 us | sup: child exited, child rc 143, detect->LOW 0.364 ms, stop->exit 132.5 ms PASS
   trial 2: final 0 high_frac 0.000 last_high 0.279 ms gap 174.5 us | sup: child exited, child rc 143, detect->LOW 0.332 ms, stop->exit 132.2 ms PASS
   trial 3: final 0 high_frac 0.000 last_high 0.000 ms gap 141.8 us | sup: child exited, child rc 143, detect->LOW 0.331 ms, stop->exit 132.4 ms PASS
   trial 4: final 0 high_frac 0.000 last_high 0.282 ms gap 134.5 us | sup: child exited, child rc 143, detect->LOW 0.341 ms, stop->exit 132.4 ms PASS
   trial 5: final 0 high_frac 0.000 last_high 0.144 ms gap 174.7 us | sup: child exited, child rc 143, detect->LOW 0.366 ms, stop->exit 132.1 ms PASS
   trial 6: final 0 high_frac 0.000 last_high 0.321 ms gap 154.8 us | sup: child exited, child rc 143, detect->LOW 0.373 ms, stop->exit 132.5 ms PASS
   trial 7: final 0 high_frac 0.000 last_high 0.332 ms gap 137.2 us | sup: child exited, child rc 143, detect->LOW 0.335 ms, stop->exit 132.3 ms PASS
   trial 8: final 0 high_frac 0.000 last_high 0.281 ms gap 196.3 us | sup: child exited, child rc 143, detect->LOW 0.323 ms, stop->exit 132.0 ms PASS
   trial 9: final 0 high_frac 0.000 last_high 0.317 ms gap 160.4 us | sup: child exited, child rc 143, detect->LOW 0.371 ms, stop->exit 132.4 ms PASS
  input after cleanup: 0
exit 0

== sup-term-3 summary (supervisor, term) ==
  S: 10/10
  final_high: 0/10
  premise_pwm_seen: True
  complete: True
   trial 0: final 0 high_frac 0.000 last_high 0.101 ms gap 299.9 us | sup: child exited, child rc 143, detect->LOW 0.337 ms, stop->exit 132.2 ms PASS
   trial 1: final 0 high_frac 0.000 last_high 0.272 ms gap 125.9 us | sup: child exited, child rc 143, detect->LOW 0.332 ms, stop->exit 134.0 ms PASS
   trial 2: final 0 high_frac 0.000 last_high 0.275 ms gap 158.1 us | sup: child exited, child rc 143, detect->LOW 0.378 ms, stop->exit 132.5 ms PASS
   trial 3: final 0 high_frac 0.000 last_high 0.000 ms gap 163.3 us | sup: child exited, child rc 143, detect->LOW 0.329 ms, stop->exit 132.4 ms PASS
   trial 4: final 0 high_frac 0.000 last_high 0.000 ms gap 220.7 us | sup: child exited, child rc 143, detect->LOW 1.474 ms, stop->exit 138.2 ms PASS
   trial 5: final 0 high_frac 0.000 last_high 0.278 ms gap 292.8 us | sup: child exited, child rc 143, detect->LOW 1.563 ms, stop->exit 137.0 ms PASS
   trial 6: final 0 high_frac 0.000 last_high 0.348 ms gap 543.1 us | sup: child exited, child rc 143, detect->LOW 0.361 ms, stop->exit 137.1 ms PASS
   trial 7: final 0 high_frac 0.000 last_high 0.327 ms gap 1085.1 us | sup: child exited, child rc 143, detect->LOW 0.395 ms, stop->exit 137.4 ms PASS
   trial 8: final 0 high_frac 0.000 last_high 0.165 ms gap 205.7 us | sup: child exited, child rc 143, detect->LOW 0.35 ms, stop->exit 136.6 ms PASS
   trial 9: final 0 high_frac 0.000 last_high 0.300 ms gap 317.9 us | sup: child exited, child rc 143, detect->LOW 1.549 ms, stop->exit 136.2 ms PASS
  input after cleanup: 0
exit 0
```

### A-15 (P26)
```
== sup-stop-1 summary (supervisor, stop) ==
  S: 10/10
  final_high: 0/10
  premise_pwm_seen: True
  complete: True
   trial 0: final 0 high_frac 0.098 last_high 52.530 ms gap 132.8 us | sup: heartbeat timeout, child rc -9, detect->LOW 3.174 ms, stop->exit None ms PASS
   trial 1: final 0 high_frac 0.000 last_high 0.000 ms gap 136.4 us | sup: heartbeat timeout, child rc -9, detect->LOW 2.864 ms, stop->exit None ms PASS
   trial 2: final 0 high_frac 0.000 last_high 0.000 ms gap 141.6 us | sup: heartbeat timeout, child rc -9, detect->LOW 2.861 ms, stop->exit None ms PASS
   trial 3: final 0 high_frac 0.000 last_high 0.000 ms gap 69.7 us | sup: heartbeat timeout, child rc -9, detect->LOW 2.789 ms, stop->exit None ms PASS
   trial 4: final 0 high_frac 0.096 last_high 52.002 ms gap 161.1 us | sup: heartbeat timeout, child rc -9, detect->LOW 2.851 ms, stop->exit None ms PASS
   trial 5: final 0 high_frac 0.000 last_high 0.000 ms gap 182.6 us | sup: heartbeat timeout, child rc -9, detect->LOW 3.477 ms, stop->exit None ms PASS
   trial 6: final 0 high_frac 0.000 last_high 0.000 ms gap 137.8 us | sup: heartbeat timeout, child rc -9, detect->LOW 2.793 ms, stop->exit None ms PASS
   trial 7: final 0 high_frac 0.098 last_high 52.547 ms gap 217.7 us | sup: heartbeat timeout, child rc -9, detect->LOW 2.855 ms, stop->exit None ms PASS
   trial 8: final 0 high_frac 0.000 last_high 0.000 ms gap 122.5 us | sup: heartbeat timeout, child rc -9, detect->LOW 3.537 ms, stop->exit None ms PASS
   trial 9: final 0 high_frac 0.099 last_high 52.710 ms gap 295.5 us | sup: heartbeat timeout, child rc -9, detect->LOW 2.933 ms, stop->exit None ms PASS
  input after cleanup: 0
exit 0

== sup-stop-2 summary (supervisor, stop) ==
  S: 10/10
  final_high: 0/10
  premise_pwm_seen: True
  complete: True
   trial 0: final 0 high_frac 0.098 last_high 52.218 ms gap 115.2 us | sup: heartbeat timeout, child rc -9, detect->LOW 2.902 ms, stop->exit None ms PASS
   trial 1: final 0 high_frac 0.000 last_high 0.000 ms gap 176.7 us | sup: heartbeat timeout, child rc -9, detect->LOW 3.151 ms, stop->exit None ms PASS
   trial 2: final 0 high_frac 0.000 last_high 0.000 ms gap 131.0 us | sup: heartbeat timeout, child rc -9, detect->LOW 3.424 ms, stop->exit None ms PASS
   trial 3: final 0 high_frac 0.099 last_high 52.698 ms gap 128.0 us | sup: heartbeat timeout, child rc -9, detect->LOW 2.936 ms, stop->exit None ms PASS
   trial 4: final 0 high_frac 0.000 last_high 0.000 ms gap 160.1 us | sup: heartbeat timeout, child rc -9, detect->LOW 3.163 ms, stop->exit None ms PASS
   trial 5: final 0 high_frac 0.099 last_high 52.707 ms gap 99.8 us | sup: heartbeat timeout, child rc -9, detect->LOW 3.201 ms, stop->exit None ms PASS
   trial 6: final 0 high_frac 0.097 last_high 51.815 ms gap 145.8 us | sup: heartbeat timeout, child rc -9, detect->LOW 2.913 ms, stop->exit None ms PASS
   trial 7: final 0 high_frac 0.000 last_high 0.000 ms gap 124.6 us | sup: heartbeat timeout, child rc -9, detect->LOW 3.282 ms, stop->exit None ms PASS
   trial 8: final 0 high_frac 0.000 last_high 0.000 ms gap 158.9 us | sup: heartbeat timeout, child rc -9, detect->LOW 2.907 ms, stop->exit None ms PASS
   trial 9: final 0 high_frac 0.098 last_high 52.325 ms gap 135.8 us | sup: heartbeat timeout, child rc -9, detect->LOW 3.05 ms, stop->exit None ms PASS
  input after cleanup: 0
exit 0

== sup-stop-3 summary (supervisor, stop) ==
  S: 10/10
  final_high: 0/10
  premise_pwm_seen: True
  complete: True
   trial 0: final 0 high_frac 0.000 last_high 0.000 ms gap 171.1 us | sup: heartbeat timeout, child rc -9, detect->LOW 2.857 ms, stop->exit None ms PASS
   trial 1: final 0 high_frac 0.100 last_high 52.980 ms gap 90.2 us | sup: heartbeat timeout, child rc -9, detect->LOW 3.386 ms, stop->exit None ms PASS
   trial 2: final 0 high_frac 0.000 last_high 0.000 ms gap 68.4 us | sup: heartbeat timeout, child rc -9, detect->LOW 2.834 ms, stop->exit None ms PASS
   trial 3: final 0 high_frac 0.099 last_high 52.525 ms gap 169.3 us | sup: heartbeat timeout, child rc -9, detect->LOW 3.279 ms, stop->exit None ms PASS
   trial 4: final 0 high_frac 0.098 last_high 52.229 ms gap 100.4 us | sup: heartbeat timeout, child rc -9, detect->LOW 3.271 ms, stop->exit None ms PASS
   trial 5: final 0 high_frac 0.099 last_high 52.094 ms gap 268.7 us | sup: heartbeat timeout, child rc -9, detect->LOW 2.926 ms, stop->exit None ms PASS
   trial 6: final 0 high_frac 0.098 last_high 52.674 ms gap 194.8 us | sup: heartbeat timeout, child rc -9, detect->LOW 2.866 ms, stop->exit None ms PASS
   trial 7: final 0 high_frac 0.000 last_high 0.000 ms gap 128.2 us | sup: heartbeat timeout, child rc -9, detect->LOW 3.647 ms, stop->exit None ms PASS
   trial 8: final 0 high_frac 0.099 last_high 52.786 ms gap 102.5 us | sup: heartbeat timeout, child rc -9, detect->LOW 3.458 ms, stop->exit None ms PASS
   trial 9: final 0 high_frac 0.097 last_high 51.974 ms gap 118.0 us | sup: heartbeat timeout, child rc -9, detect->LOW 2.901 ms, stop->exit None ms PASS
  input after cleanup: 0
exit 0
```
