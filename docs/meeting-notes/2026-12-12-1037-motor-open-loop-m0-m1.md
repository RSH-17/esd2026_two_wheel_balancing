# 회의록: 바퀴를 띄운 모터 열린 루프 시험 — 도구 · M0 · M0q 통과 · 첫 구동 M1 탐색 (무효)

**Date**: 2026-12-12 · **세션**: [10:37]–[11:38] (Pi 재부팅으로 [11:15] 에 같은 대화를 이어 감) · **Status**: Draft
**작성**: 에이전트 (Claude Code · Opus 5.5, Pi 에서 실행, 세션 종료 시 작성) · **검토**: 류시현 [HH:MM — 학생이 채움]
**직전 회의록**: `docs/meeting-notes/2026-12-12-0855-pwm-loopback-stop-supervisor.md`

> Pi 에서 진행함. **모터에 처음 전원을 넣음** ([11:25] `m1-scout`, 바퀴를 받침대로 띄움). GPIO 를 쓰는 런은 모두 류시현이 실행함. 에이전트는 IMU 읽기 (재부팅 후 인식 확인) · 로그 분석 · `check_log` 만 실행함.
> 실험 기록: `logs/experiments/2026-12-12-motor-open-loop.md` (수치의 원본)

## 진행

### [10:37] 세션 시작 — 진행 상황 보고 (P1)
- `session_start_time: 2026-12-12 10:37 KST` · `git pull` 최신 (훅 정상). handoff · 직전 세션 커밋 (`cb94a0f` … `e403a65`) 확인
- 단계별 진척 (IMU 보정 · 200 Hz 루프 · 루프백 탐색 · 감시 프로세스 확증 완료, 모터 미구동) 과 handoff 의 다음 작업 시퀀스를 계획으로 보고함. 커밋되지 않은 `ai-usage.md` 변경 (학생이 채운 검토 범위) 을 알림

### [10:38]–[10:39] 기록 정리 · 파일 구조 (P2–P3)
- 학생이 쓴 `ai-usage.md` 검토 범위를 고치지 않고 커밋함 (`5e9e3ed`)
- S3 실행 순서 1 → 3 → 2 의 이유를 「실행 실수」 로 실험 기록 · 회의록에 반영함 (`fc335af`)
- 파일 구조를 보고함. 폐기한 Arduino 경로 (`serial_link.py` · `firmware/`) · TEMP 도구 · 다른 주제 문서가 남아 있음을 알리고, 정리는 시연 뒤로 권고함

### [10:41]–[10:55] 모터 시험 계획 · 도구 · 사전등재 (P4–P5)
- 계획: 대응 · 방향 · 데드존 (`ramp`) 과 명령 대 속도 (`speed`). 엔코더가 없어 데드존은 눈으로 보고 Enter, 속도는 휴대폰 녹화로 셈 (승인 [10:49], 받침대로 띄움)
- `tools/motor_open_loop.py` 작성: 감시 프로세스 없이 시작되면 스스로 그 아래로 다시 실행함, 대기 중에도 매 tick 0 을 써서 하트비트 유지, `q` · Ctrl-C 비상 정지, 시작 조건 6 개 + 전압 (스위치 ON 이고 9.9 V 미만이면 거부), 이 시험의 듀티 상한 0.40 (`hw/limits.py` 는 그대로). 가짜 GPIO 시험 13 개, 변형 2 개 (하트비트 끊김 · `q` 무시) 를 시험이 잡음 (`4ccf0cb`)
- 사전등재 M0 · M0q · M1 · M2 · M3 (`539e830`)

### [10:58]–[11:00] 배선 순서 · 세션 유지 (P6–P7)
- 학생이 MDD3A 연결과 재부팅 시 세션 유지를 물음. 전원이 없는 MDD3A 입력에 PWM 을 넣어도 되는지 데이터시트로 확인하지 않았으므로 M0 · M0q 는 **루프백 배선 그대로 (MDD3A 미연결)** 실행하기를 권고함 → 승인 [11:00]
- 세션은 Pi 디스크에 저장되어 `claude --continue` 로 이어갈 수 있다고 답함

### [11:02]–[11:03] ⚠ 사고 — `m0` 무효 (P8–P9)
- 첫 이상 (시간순): 첫 표시 tick 2957 (0.14) → tick 4729–5988 (0.26–0.34) 에 빈 Enter 18 회 → 0.40 · 0.38 에서 `none` 2 회가 표시로 기록됨 → `q` 로 중단. `check_log` PASS, 쓰기 · 하트비트 8406 = tick, 감시 프로세스 4/4 LOW 0.381 ms
- 원인 (코드로 확인한 사실): 도구가 현재 단계 · 듀티를 출력하지 않아 「올라갈 때 1 번 · 내려갈 때 1 번」 을 따를 수 없고, 구동 중의 글자 입력도 표시로 받음. **에이전트의 설계 결함.** 연속 입력의 이유는 확인하지 않음
- 단계마다 듀티 한 줄 · UP / DOWN 안내를 출력하고 빈 Enter 만 표시로 받도록 고침, 시험 추가 · 변형 확인 (`eaf3456`). 무효 기록 (`83f6aa1` · `9a259b3`)

### [11:05]–[11:13] `m0-2` 무효 · M0 · M0q 통과 (P10–P14)
- `m0-2` 를 학생이 실수로 Ctrl-C 로 끊음 (류시현 확인 [11:06]). 같은 이름은 덮어쓰기 방지로 다시 실행되지 않음 → 새 이름 `m0-3`
- `m0-3` 통과 (아래 측정), `m0-abort` (M0q) 통과. 원본 (`168db49` · `8fef97e` · `f6aeb71`), 기록 (`0329939`)

### [11:15]–[11:21] Pi 재부팅 · 재연결 확인 (P15)
- 학생이 Pi 를 끄고 MDD3A 를 연결함 (GPIO12 → M1A, 13 → M1B, 18 → M2A, 19 → M2B, 물리 핀 34 → GND). `claude --continue` 로 대화를 이어 감
- 확인: IMU 레지스터 5 개 설정값 일치, 샘플 3 개 정상 (`az` ≈ −17280), 그룹 `gpio` · `i2c` 유지, 작업 트리 깨끗함
- **불일치**: 재개 시 훅의 `session_start_time` 은 11:15 인데 `uptime -s` 의 부팅 시각은 11:20:04 임. 원인 미확인 (가설: RTC 가 없는 Pi 에서 시계 동기 전에 훅이 실행됨)
- 배터리 10.03 V (스위치 ON). 저전압 기준 9.9 V 와의 여유가 작아, 대응 · 방향 탐색은 지금 · 데드존 · 속도 확증은 충전 후를 권고함

### [11:25]–[11:34] ⚠ 사고 — 첫 구동 `m1-scout` 무효 (P16–P18)
- 학생이 이번 런만 L · R 을 관찰자 기준 (+X 정면에서 마주 봄) 으로 입력하고, 다음부터 로봇 기준으로 하기로 함 ([11:29]–[11:30])
- `check_log` VOID: tick 84200 (u_r− 내리는 중, 0.16) 에서 간격 8.52 ms 1 회, 다음 두 tick 2.59 · 3.89 ms. 그 밖에 6 ms 초과 2 회 (질문 대기 중). IMU 오류 0. 원인 미확인
- 관찰 (무효 · 탐색, 결론에 쓰지 않음): `u_l` → 로봇 왼쪽, `u_r` → 로봇 오른쪽 (단계마다 바퀴 하나). **두 바퀴 모두 u > 0 이 뒤 (B) 방향** (§8-B 부호와 반대). 시작 표시 0.02–0.04, 4 단계 모두 명령 0 이후에 정지 표시. 받침대 위 기울기 −0.65 ~ −0.02°. 감시 프로세스 4/4 LOW. 원본 `e61be97`

### [11:35]–[11:38] 사전등재 변경 · 충전 결정 (P19–P22)
- 학생 관찰: 실제로는 4 단계 모두 0.02 에서 움직이기 시작함 (Enter 가 늦음)
- M2 램프를 0 → 0.06, 0.005 간격, 단계마다 2.0 s 로 바꿈 (승인 [11:36]). 도구 수정 (`05f4910`), 실험 기록 1-1 절 추가 · `m1-scout` 무효 기록 (`8ad4743`)
- 두 전압 (10.03 · 10.6 V) 모두 스위치 ON 에서 잼 (학생 확인 [11:37]), 4 분 사이 0.57 V 차이의 원인은 미확인 (`8a4e7d3`). 충전 후 M2 · M3 진행으로 결정 ([11:38], `da4c3e0`)
- 3S · BMS 없음이므로 셀별 밸런스 충전기인지 확인을 요청함 (답 전에 세션 종료)

## 측정

**정합 축**: 같은 램프 (M0 · M1 은 0.02 간격 · 1.5 s, 0 → 0.40 → 0) · 같은 명령 순서 (u_l+ → u_l− → u_r+ → u_r−)
**실제 적용값**: 쓰기 200 Hz · PWM 1000 Hz · 듀티 상한 0.40 · M0 · M0q 는 루프백 배선 · 스위치 OFF, `m1-scout` 는 MDD3A 연결 · 스위치 ON · 전압 10.6 → 10.38 V (스위치 ON, 측정 위치 미확인)
**로그 무결성**: `tools/check_log.py` — PASS 3 (`m0` · `m0-3` · `m0-abort`) / VOID 1 (`m1-scout`) / 미실행 1 (`m0-2`, 무효 런)

| 런 | 단계 | 종료 코드 | `check_log` | 감시 프로세스 | 판정 | 로그 |
|---|---|---|---|---|---|---|
| `m0` | M0 | 1 (`q`) | PASS (n = 8406, 최대 5.2 ms) | 4/4 LOW, 0.381 ms | 무효 (표시 20 / 1, 3 단계 미실행) | `logs/runs/2026-12-12-motor-open-loop/m0*` |
| `m0-2` | M0 | 1 (Ctrl-C) | 미실행 | 4/4 LOW, 0.342 ms | 무효 (실수로 중단) | `.../m0-2*` |
| `m0-3` | M0 | 0 | PASS (n = 56819, 최대 6.5 ms) | 4/4 LOW, 0.380 ms | **통과** (표시 4/4 단계 1 / 1, 쓰기 = tick) | `.../m0-3*` |
| `m0-abort` | M0q | 1 (`q`, 0.10) | PASS (n = 2255, 최대 5.2 ms) | 4/4 LOW, 0.336 ms | **통과** | `.../m0-abort*` |
| `m1-scout` | M1 | 0 | **VOID** (최대 8.5 ms, 1 회) | 4/4 LOW, 0.372 ms | 무효 (§4-5) | `.../m1-scout*` |

요약 표 (mean ± sd) 는 없음: 확증 런 (n ≥ 3) 을 아직 하지 않음.

**판정**: M0 · M0q 통과 (도구 · 하트비트 · `q` 정지 · 감시 프로세스 LOW 가 실제 lgpio 에서 동작함, 단 MDD3A 미연결). M1 은 무효이며 관찰은 결론에 쓰지 않음.

## 결정 / 미결

- **결정**: `ai-usage.md` 의 학생 검토 범위를 그대로 커밋함, S3 순서 1 → 3 → 2 는 실행 실수 — 류시현 · [10:38]
- **결정**: 모터 시험 계획 승인, 속도는 휴대폰 녹화, 바퀴는 받침대로 띄움 — 류시현 · [10:49]
- **결정**: M0 · M0q 는 루프백 배선 그대로 (MDD3A 미연결) 실행 — 류시현 · [11:00] (에이전트 권고)
- **결정**: 도구 수정 후 `m0-2` 재실행 — 류시현 · [11:03]. `m0-2` 는 실수로 중단 — 류시현 · [11:06]
- **결정**: `m1-scout` 만 관찰자 기준 L · R, 이후 로봇 기준 — 류시현 · [11:30]
- **결정**: M2 램프 0 → 0.06 · 0.005 간격 · 2.0 s — 류시현 · [11:36] (에이전트 제안)
- **결정**: 충전한 뒤 M2 · M3 진행 — 류시현 · [11:38] (에이전트 추천)
- **가정** (에이전트가 정함, 학생 확인 필요): 이 시험의 듀티 상한 0.40 · 속도 단계 0.1–0.4 · 유지 5 s / 정지 3 s · 영상 계수 구간 (움직임 시작 후 1.0–4.0 s) · 저전압 기준 9.9 V (12-11 가정 그대로) · 런마다 전압을 MDD3A `VB+`–`VB-` 에서 잼
- **미결**: 부호 반전 방법 (A · B 핀 배정 교체 / 명령 부호 반전) — 류시현 · 에이전트 권고: M2 에서 3/3 확정 뒤 각도 루프 계획에 넣음
- **미결**: 충전기가 셀별 밸런스 충전인지 — 류시현 (확인 전 충전하지 않기를 권고)
- **미결**: `m1-scout` 의 8.5 ms 간격 원인 — 에이전트 권고: M2 에서 다시 VOID 가 나면 따로 추적 계획
- **미결**: 전압 10.03 → 10.6 V 차이 · 재개 시각 11:15 와 부팅 11:20:04 의 불일치 — 원인 미확인
- **미결 (이전부터)**: T1 듀티 편향 · T5 가끔 20 ms · 하트비트 50 ms 가정 · ROS 2 필수 여부 · 엔코더 없이 위치 drift · 규칙 개정 후보 · 비어 있는 검토 기록

## 프롬프트 기록

| # | 시각 (`prompt_time`) | 프롬프트 (원문) |
|---|---|---|
| P1 | [10:37] | 현재 프로젝트 진행 상황을 정리해봐 |
| P2 | [10:38] | ai-usage 커밋, S3 1,3,2는 실행 실수 |
| P3 | [10:39] | 응, 고치고 현재 프로젝트 파일 구조 보고해 |
| P4 | [10:41] | 모터 시험 계획 작성해봐 |
| P5 | [10:49] | 응, 녹화로 하고 받침대에 올려서 띄울게 |
| P6 | [10:58] | 모터 드라이버랑 전선으로 이제 연결되어야 하는거지. rpi를 껏다가 켜도 session은 유지돼? |
| P7 | [11:00] | 현재 루프백 배선 그대로 M0와 M0q는 돌려도 되면 그대로 진행하자 |
| P8 | [11:02] | (붙여 넣은 출력만 — 부록 A-1) |
| P9 | [11:03] | 응, 도구 고치고 m0-2 다시 돌리자 |
| P10 | [11:05] | 지금 중간에 끊었더니 다시 실행이 안 돼. |
| P11 | [11:06] | 실수로 끊은 거야, m0-3 돌려볼게 |
| P12 | [11:11] | (붙여 넣은 출력만 — 부록 A-2) |
| P13 | [11:13] | (붙여 넣은 출력만 — 부록 A-3) |
| P14 | [11:14] | 실험 정리 해 |
| P15 | [11:21] | 현재 다시 연결된 상태고, 배터리 전압은 10.03v야 |
| P16 | [11:29] | 내가 첨부할 내용은 R을 정면에서 바라봤을 때, 오른쪽이야 참고해 |
| P17 | [11:30] | 정면은 +X가 맞아. 이번 경우만 바라본 기준의 L, R이고 다음부터는 로봇 기준으로 할거야 |
| P18 | [11:34] | (붙여 넣은 출력만 — 부록 A-4) |
| P19 | [11:35] | 실제 start의 경우 0.02부터 움직이기 시작했어. |
| P20 | [11:36] | 응, 변경안대로 사전등재 고치고 도구 수정해 |
| P21 | [11:37] | 각각 스위치는 ON 상태야. |
| P22 | [11:38] | 충전하고 진행 |
| P23 | [11:38] | /session-close |
| P24 | [11:42] | 학생이 검토한 범위 : "실제 모터 동작을 확인하고 잘못 측정된 값을 수정함." |

- 대화 요약 (compaction) 은 없었고 프롬프트 24 개를 모두 옮김 (P24 는 종료 커밋 `828eaf4` 뒤에 입력됨). 붙여 넣은 터미널 출력은 표에 번호만 두고 전문을 부록 A 에 원문 그대로 둠
- P23 뒤에 자동으로 들어온 종료 절차 문구는 학생이 입력한 것이 아니어서 뺌. 측정 스크립트의 시작 조건 질문에 답한 내용은 이 대화에 입력한 것이 아니며, 답과 시각이 런마다 `-meta.json` 에 있음

## 논의 흐름

### ① 루프백 배선 그대로 M0 실행 (P6–P7, [10:58]–[11:00], 제안: 학생 질문 → 에이전트 권고)
- **에이전트 응답 요지**: 전원 없는 MDD3A 입력에 PWM 을 넣는 것은 데이터시트 미확인이므로 M0 · M0q 를 MDD3A 연결 전에 하기를 권고함
- **이 프롬프트가 없었다면**: 사전등재대로 MDD3A 를 연결한 채 스위치 OFF 로 M0 을 실행했을 것

### ② 관찰자 기준 L · R (P16–P17, [11:29]–[11:30], 제안: 학생)
- **에이전트 응답 요지**: 관찰자 오른쪽 = 로봇 왼쪽으로 해석하고 「정면 = +X」 를 확인받음
- **이 프롬프트가 없었다면**: `R` 을 로봇 오른쪽으로 읽어 `u_l` → 오른쪽이라는 반대 대응으로 기록했을 것

### ③ 실제 시작은 0.02 (P19, [11:35], 제안: 학생)
- **에이전트 응답 요지**: 무부하 데드존이 0.02 간격보다 작다고 보고 M2 램프를 0.005 간격 · 0.06 상한으로 바꾸자고 제안함
- **이 프롬프트가 없었다면**: 표시값 0.04 를 시작 듀티로 읽고 0.02 간격 그대로 M2 를 진행해, 정지 듀티를 구별하지 못하는 측정을 3 회 반복했을 것

### ④ 충전 후 진행 (P22, [11:38], 제안: 에이전트 추천 → 학생 결정)
- **에이전트 응답 요지**: 10 V 근처에서 잰 데드존 · 속도는 시연 때의 전압과 조건이 다르다고 설명함
- **이 프롬프트가 없었다면**: 10.4 V 근처에서 M2 를 진행했을 것

## 규칙 개정 후보
- 대화형 측정 도구가 현재 단계를 보여 주지 않아 `m0` 이 무효가 됨 → 「사람이 판단해 입력하는 측정 도구는 지금 무엇을 판단할 차례인지 화면에 표시하고, 기대하지 않은 입력은 기록만 하고 무시함」
- 좌우 기준이 정해지지 않아 `m1-scout` 에서 관찰자 기준으로 입력됨 → 「좌우 · 앞뒤를 묻는 질문은 기준 (로봇 기준, 앞 = +X) 을 질문 문구에 적음」 (§8-B 보강 후보)
- 4 분 사이 같은 상태의 전압이 0.57 V 다르게 기록됨 → 「`vbat` 측정 위치를 한 곳으로 정해 적음」 (§8-B 보강 후보)

## 다음 할 일 · 관련 커밋
- [ ] 류시현: 이 회의록 · 실험 기록 검토 (L · R 변환, 무효 판정, 가정), `ai-usage.md` 검토 범위 채우기
- [ ] 류시현: 충전기 방식 확인 → 지켜보며 충전
- [ ] M2 `ramp-1..3` (로봇 기준 L · R) → M3 `speed-scout` · `speed-1..3`
- `5e9e3ed` · `fc335af` — 기록 정리
- `4ccf0cb` · `539e830` — 모터 시험 도구 · 사전등재
- `eaf3456` · `05f4910` — 도구 수정 (단계 표시 · 빈 Enter 만 표시 / 0.005 간격 램프)
- `83f6aa1` · `168db49` · `8fef97e` · `f6aeb71` · `e61be97` — 원본 로그
- `9a259b3` · `0329939` · `8ad4743` · `8a4e7d3` · `da4c3e0` — 실험 기록

## 부록 A — 붙여 넣은 출력 원문

### A-1 (P8, `m0`)
```
python3 tools/motor_open_loop.py ramp m0 --switch off
not under the supervisor: starting it now
Start conditions (AGENTS.md 4-8). Answer y only if you checked it now.
  the robot sits on the stand and neither wheel touches anything? [y/N] y
  the hand switch is within reach? [y/N] y
  wire insulation and terminals were checked just now? [y/N] y
  the floor under the robot is non-flammable and 2 m around is clear? [y/N] y
  someone will watch the robot for the whole run? [y/N] y
  the motor switch is OFF? [y/N] y
  battery voltage now, multimeter at the pack [V] (- if not measured): -
[1/4] next: u_l+. Enter = start, q = stop

  running u_l+

  mark: up at duty 0.14

  mark: up at duty 0.26

  mark: up at duty 0.26

  mark: up at duty 0.26

  mark: up at duty 0.28

  mark: up at duty 0.28

  mark: up at duty 0.28

  mark: up at duty 0.28

  mark: up at duty 0.30

  mark: up at duty 0.30

  mark: up at duty 0.30

  mark: up at duty 0.30

  mark: up at duty 0.30

  mark: up at duty 0.32

  mark: up at duty 0.32

  mark: up at duty 0.32

  mark: up at duty 0.32

  mark: up at duty 0.32

  mark: up at duty 0.34
none
  mark: up at duty 0.40
none
  mark: down at duty 0.38
q
STOPPED  Aborted('q typed'): estop now
{
  "ticks": 8406,
  "rows_written": 8406,
  "overruns": 0,
  "dt_ms_mean": 5.000016884830458,
  "dt_ms_max": 5.207199,
  "drive_writes": 8406,
  "drive_clipped": 0,
  "max_abs_u": 0.4,
  "imu_fault_counts": {
    "i2c": 0,
    "all_zero": 0,
    "frozen": 0,
    "gyro_sat": 0,
    "register": 0
  },
  "vbat_after": null
}
  u_l+  start 0.14  stop 0.38 (down)  marks 20/1  wheel None dir None
  u_l-  start None  stop None (None)  marks 0/0  wheel None dir None
  u_r+  start None  stop None (None)  marks 0/0  wheel None dir None
  u_r-  start None  stop None (None)  marks 0/0  wheel None dir None
done  /home/ryu/esd2026_two_wheel_balancing/logs/runs/2026-12-12-motor-open-loop/m0.csv  (now: python3 tools/check_log.py /home/ryu/esd2026_two_wheel_balancing/logs/runs/2026-12-12-motor-open-loop/m0.csv --rate 200)
supervisor: child exited; child rc 1; pins LOW {12: True, 13: True, 18: True, 19: True} 0.381 ms after detection
```

### A-2 (P12, `m0-3`)
```
[1/4] next: u_l+. Enter = start, q = stop

  running u_l+
== UP: press Enter once when the wheel starts turning ==
    up u_l +0.02 u_r +0.00
    up u_l +0.04 u_r +0.00
    up u_l +0.06 u_r +0.00
    up u_l +0.08 u_r +0.00

  mark: up at duty 0.08
    up u_l +0.10 u_r +0.00
    up u_l +0.12 u_r +0.00
    up u_l +0.14 u_r +0.00
    up u_l +0.16 u_r +0.00
    up u_l +0.18 u_r +0.00
    up u_l +0.20 u_r +0.00
    up u_l +0.22 u_r +0.00
    up u_l +0.24 u_r +0.00
    up u_l +0.26 u_r +0.00
    up u_l +0.28 u_r +0.00
    up u_l +0.30 u_r +0.00
    up u_l +0.32 u_r +0.00
    up u_l +0.34 u_r +0.00
    up u_l +0.36 u_r +0.00
    up u_l +0.38 u_r +0.00
    up u_l +0.40 u_r +0.00
== DOWN: press Enter once when the wheel stops ==
    down u_l +0.40 u_r +0.00
    down u_l +0.38 u_r +0.00
    down u_l +0.36 u_r +0.00
    down u_l +0.34 u_r +0.00
    down u_l +0.32 u_r +0.00

  mark: down at duty 0.32
    down u_l +0.30 u_r +0.00
    down u_l +0.28 u_r +0.00
    down u_l +0.26 u_r +0.00
    down u_l +0.24 u_r +0.00
    down u_l +0.22 u_r +0.00
    down u_l +0.20 u_r +0.00
    down u_l +0.18 u_r +0.00
    down u_l +0.16 u_r +0.00
    down u_l +0.14 u_r +0.00
    down u_l +0.12 u_r +0.00
    down u_l +0.10 u_r +0.00
    down u_l +0.08 u_r +0.00
    down u_l +0.06 u_r +0.00
    down u_l +0.04 u_r +0.00
    down u_l +0.02 u_r +0.00
== ZERO: command 0 ==
    tail u_l +0.00 u_r +0.00
  which wheel turned? L / R / both / none
none
  which way, robot front = +X? F / B / none
none
[2/4] next: u_l-. Enter = start, q = stop

  running u_l-
== UP: press Enter once when the wheel starts turning ==
    up u_l -0.02 u_r +0.00
    up u_l -0.04 u_r +0.00
    up u_l -0.06 u_r +0.00
    up u_l -0.08 u_r +0.00
    up u_l -0.10 u_r +0.00
    up u_l -0.12 u_r +0.00

  mark: up at duty 0.12
    up u_l -0.14 u_r +0.00
    up u_l -0.16 u_r +0.00
    up u_l -0.18 u_r +0.00
    up u_l -0.20 u_r +0.00
    up u_l -0.22 u_r +0.00
    up u_l -0.24 u_r +0.00
    up u_l -0.26 u_r +0.00
    up u_l -0.28 u_r +0.00
    up u_l -0.30 u_r +0.00
    up u_l -0.32 u_r +0.00
    up u_l -0.34 u_r +0.00
    up u_l -0.36 u_r +0.00
    up u_l -0.38 u_r +0.00
    up u_l -0.40 u_r +0.00
== DOWN: press Enter once when the wheel stops ==
    down u_l -0.40 u_r +0.00
    down u_l -0.38 u_r +0.00
    down u_l -0.36 u_r +0.00
    down u_l -0.34 u_r +0.00

  mark: down at duty 0.34
    down u_l -0.32 u_r +0.00
    down u_l -0.30 u_r +0.00
    down u_l -0.28 u_r +0.00
    down u_l -0.26 u_r +0.00
    down u_l -0.24 u_r +0.00
    down u_l -0.22 u_r +0.00
    down u_l -0.20 u_r +0.00
    down u_l -0.18 u_r +0.00
    down u_l -0.16 u_r +0.00
    down u_l -0.14 u_r +0.00
    down u_l -0.12 u_r +0.00
    down u_l -0.10 u_r +0.00
    down u_l -0.08 u_r +0.00
    down u_l -0.06 u_r +0.00
    down u_l -0.04 u_r +0.00
    down u_l -0.02 u_r +0.00
== ZERO: command 0 ==
    tail u_l +0.00 u_r +0.00
  which wheel turned? L / R / both / none
none
  which way, robot front = +X? F / B / none
none
[3/4] next: u_r+. Enter = start, q = stop

  running u_r+
== UP: press Enter once when the wheel starts turning ==
    up u_l +0.00 u_r +0.02
    up u_l +0.00 u_r +0.04
    up u_l +0.00 u_r +0.06
    up u_l +0.00 u_r +0.08
    up u_l +0.00 u_r +0.10
    up u_l +0.00 u_r +0.12
    up u_l +0.00 u_r +0.14
    up u_l +0.00 u_r +0.16
    up u_l +0.00 u_r +0.18
    up u_l +0.00 u_r +0.20
    up u_l +0.00 u_r +0.22

  mark: up at duty 0.22
    up u_l +0.00 u_r +0.24
    up u_l +0.00 u_r +0.26
    up u_l +0.00 u_r +0.28
    up u_l +0.00 u_r +0.30
    up u_l +0.00 u_r +0.32
    up u_l +0.00 u_r +0.34
    up u_l +0.00 u_r +0.36
    up u_l +0.00 u_r +0.38
    up u_l +0.00 u_r +0.40
== DOWN: press Enter once when the wheel stops ==
    down u_l +0.00 u_r +0.40
    down u_l +0.00 u_r +0.38
    down u_l +0.00 u_r +0.36
    down u_l +0.00 u_r +0.34
    down u_l +0.00 u_r +0.32
    down u_l +0.00 u_r +0.30
    down u_l +0.00 u_r +0.28
    down u_l +0.00 u_r +0.26
    down u_l +0.00 u_r +0.24
    down u_l +0.00 u_r +0.22
    down u_l +0.00 u_r +0.20

  mark: down at duty 0.20
    down u_l +0.00 u_r +0.18
    down u_l +0.00 u_r +0.16
    down u_l +0.00 u_r +0.14
    down u_l +0.00 u_r +0.12
    down u_l +0.00 u_r +0.10
    down u_l +0.00 u_r +0.08
    down u_l +0.00 u_r +0.06
    down u_l +0.00 u_r +0.04
    down u_l +0.00 u_r +0.02
== ZERO: command 0 ==
    tail u_l +0.00 u_r +0.00
  which wheel turned? L / R / both / none
none
  which way, robot front = +X? F / B / none
none
[4/4] next: u_r-. Enter = start, q = stop

  running u_r-
== UP: press Enter once when the wheel starts turning ==
    up u_l +0.00 u_r -0.02
    up u_l +0.00 u_r -0.04
    up u_l +0.00 u_r -0.06

  mark: up at duty 0.06
    up u_l +0.00 u_r -0.08
    up u_l +0.00 u_r -0.10
    up u_l +0.00 u_r -0.12
    up u_l +0.00 u_r -0.14
    up u_l +0.00 u_r -0.16
    up u_l +0.00 u_r -0.18
    up u_l +0.00 u_r -0.20
    up u_l +0.00 u_r -0.22
    up u_l +0.00 u_r -0.24
    up u_l +0.00 u_r -0.26
    up u_l +0.00 u_r -0.28
    up u_l +0.00 u_r -0.30
    up u_l +0.00 u_r -0.32
    up u_l +0.00 u_r -0.34
    up u_l +0.00 u_r -0.36
    up u_l +0.00 u_r -0.38
    up u_l +0.00 u_r -0.40
== DOWN: press Enter once when the wheel stops ==
    down u_l +0.00 u_r -0.40
    down u_l +0.00 u_r -0.38
    down u_l +0.00 u_r -0.36
    down u_l +0.00 u_r -0.34
    down u_l +0.00 u_r -0.32
    down u_l +0.00 u_r -0.30
    down u_l +0.00 u_r -0.28

  mark: down at duty 0.28
    down u_l +0.00 u_r -0.26
    down u_l +0.00 u_r -0.24
    down u_l +0.00 u_r -0.22
    down u_l +0.00 u_r -0.20
    down u_l +0.00 u_r -0.18
    down u_l +0.00 u_r -0.16
    down u_l +0.00 u_r -0.14
    down u_l +0.00 u_r -0.12
    down u_l +0.00 u_r -0.10
    down u_l +0.00 u_r -0.08
    down u_l +0.00 u_r -0.06
    down u_l +0.00 u_r -0.04
    down u_l +0.00 u_r -0.02
== ZERO: command 0 ==
    tail u_l +0.00 u_r +0.00
  which wheel turned? L / R / both / none
none
  which way, robot front = +X? F / B / none
none
battery voltage now [V] (- if not measured)
-
{
  "ticks": 56819,
  "rows_written": 56819,
  "overruns": 1,
  "dt_ms_mean": 5.0000030633250026,
  "dt_ms_max": 6.455885,
  "drive_writes": 56819,
  "drive_clipped": 0,
  "max_abs_u": 0.4,
  "imu_fault_counts": {
    "i2c": 0,
    "all_zero": 0,
    "frozen": 0,
    "gyro_sat": 0,
    "register": 0
  },
  "vbat_after": null
}
  u_l+  start 0.08  stop 0.32 (down)  marks 1/1  wheel none dir none
  u_l-  start 0.12  stop 0.34 (down)  marks 1/1  wheel none dir none
  u_r+  start 0.22  stop 0.2 (down)  marks 1/1  wheel none dir none
  u_r-  start 0.06  stop 0.28 (down)  marks 1/1  wheel none dir none
done  /home/ryu/esd2026_two_wheel_balancing/logs/runs/2026-12-12-motor-open-loop/m0-3.csv  (now: python3 tools/check_log.py /home/ryu/esd2026_two_wheel_balancing/logs/runs/2026-12-12-motor-open-loop/m0-3.csv --rate 200)
supervisor: child exited; child rc 0; pins LOW {12: True, 13: True, 18: True, 19: True} 0.380 ms after detection
```

### A-3 (P13, `m0-abort`)
```
[1/4] next: u_l+. Enter = start, q = stop

  running u_l+
== UP: press Enter once when the wheel starts turning ==
    up u_l +0.02 u_r +0.00
    up u_l +0.04 u_r +0.00
    up u_l +0.06 u_r +0.00
    up u_l +0.08 u_r +0.00
    up u_l +0.10 u_r +0.00
q
STOPPED  Aborted('q typed'): estop now
{
  "ticks": 2255,
  "rows_written": 2255,
  "overruns": 0,
  "dt_ms_mean": 5.000067518189884,
  "dt_ms_max": 5.192512,
  "drive_writes": 2255,
  "drive_clipped": 0,
  "max_abs_u": 0.1,
  "imu_fault_counts": {
    "i2c": 0,
    "all_zero": 0,
    "frozen": 0,
    "gyro_sat": 0,
    "register": 0
  },
  "vbat_after": null
}
  u_l+  start None  stop None (None)  marks 0/0  wheel None dir None
  u_l-  start None  stop None (None)  marks 0/0  wheel None dir None
  u_r+  start None  stop None (None)  marks 0/0  wheel None dir None
  u_r-  start None  stop None (None)  marks 0/0  wheel None dir None
done  /home/ryu/esd2026_two_wheel_balancing/logs/runs/2026-12-12-motor-open-loop/m0-abort.csv  (now: python3 tools/check_log.py /home/ryu/esd2026_two_wheel_balancing/logs/runs/2026-12-12-motor-open-loop/m0-abort.csv --rate 200)
supervisor: child exited; child rc 1; pins LOW {12: True, 13: True, 18: True, 19: True} 0.336 ms after detection
```

### A-4 (P18, `m1-scout`)
```
[1/4] next: u_l+. Enter = start, q = stop

  running u_l+
== UP: press Enter once when the wheel starts turning ==
    up u_l +0.02 u_r +0.00
    up u_l +0.04 u_r +0.00

  mark: up at duty 0.04
    up u_l +0.06 u_r +0.00
    up u_l +0.08 u_r +0.00
    up u_l +0.10 u_r +0.00
    up u_l +0.12 u_r +0.00
    up u_l +0.14 u_r +0.00
    up u_l +0.16 u_r +0.00
    up u_l +0.18 u_r +0.00
    up u_l +0.20 u_r +0.00
    up u_l +0.22 u_r +0.00
    up u_l +0.24 u_r +0.00
    up u_l +0.26 u_r +0.00
    up u_l +0.28 u_r +0.00
    up u_l +0.30 u_r +0.00
    up u_l +0.32 u_r +0.00
    up u_l +0.34 u_r +0.00
    up u_l +0.36 u_r +0.00
    up u_l +0.38 u_r +0.00
    up u_l +0.40 u_r +0.00
== DOWN: press Enter once when the wheel stops ==
    down u_l +0.40 u_r +0.00
    down u_l +0.38 u_r +0.00
    down u_l +0.36 u_r +0.00
    down u_l +0.34 u_r +0.00
    down u_l +0.32 u_r +0.00
    down u_l +0.30 u_r +0.00
    down u_l +0.28 u_r +0.00
    down u_l +0.26 u_r +0.00
    down u_l +0.24 u_r +0.00
    down u_l +0.22 u_r +0.00
    down u_l +0.20 u_r +0.00
    down u_l +0.18 u_r +0.00
    down u_l +0.16 u_r +0.00
    down u_l +0.14 u_r +0.00
    down u_l +0.12 u_r +0.00
    down u_l +0.10 u_r +0.00
    down u_l +0.08 u_r +0.00
    down u_l +0.06 u_r +0.00
    down u_l +0.04 u_r +0.00
    down u_l +0.02 u_r +0.00
== ZERO: command 0 ==
    tail u_l +0.00 u_r +0.00

  mark: tail at duty 0.00
  which wheel turned? L / R / both / none
R
  which way, robot front = +X? F / B / none
B 
[2/4] next: u_l-. Enter = start, q = stop

  running u_l-
== UP: press Enter once when the wheel starts turning ==
    up u_l -0.02 u_r +0.00
    up u_l -0.04 u_r +0.00

  mark: up at duty 0.04
    up u_l -0.06 u_r +0.00
    up u_l -0.08 u_r +0.00
    up u_l -0.10 u_r +0.00
    up u_l -0.12 u_r +0.00
    up u_l -0.14 u_r +0.00
    up u_l -0.16 u_r +0.00
    up u_l -0.18 u_r +0.00
    up u_l -0.20 u_r +0.00
    up u_l -0.22 u_r +0.00
    up u_l -0.24 u_r +0.00
    up u_l -0.26 u_r +0.00
    up u_l -0.28 u_r +0.00
    up u_l -0.30 u_r +0.00
    up u_l -0.32 u_r +0.00
    up u_l -0.34 u_r +0.00
    up u_l -0.36 u_r +0.00
    up u_l -0.38 u_r +0.00
    up u_l -0.40 u_r +0.00
== DOWN: press Enter once when the wheel stops ==
    down u_l -0.40 u_r +0.00
    down u_l -0.38 u_r +0.00
    down u_l -0.36 u_r +0.00
    down u_l -0.34 u_r +0.00
    down u_l -0.32 u_r +0.00
    down u_l -0.30 u_r +0.00
    down u_l -0.28 u_r +0.00
    down u_l -0.26 u_r +0.00
    down u_l -0.24 u_r +0.00
    down u_l -0.22 u_r +0.00
    down u_l -0.20 u_r +0.00
    down u_l -0.18 u_r +0.00
    down u_l -0.16 u_r +0.00
    down u_l -0.14 u_r +0.00
    down u_l -0.12 u_r +0.00
    down u_l -0.10 u_r +0.00
    down u_l -0.08 u_r +0.00
    down u_l -0.06 u_r +0.00
    down u_l -0.04 u_r +0.00
    down u_l -0.02 u_r +0.00
== ZERO: command 0 ==
    tail u_l +0.00 u_r +0.00

  mark: tail at duty 0.00
  which wheel turned? L / R / both / none
R
  which way, robot front = +X? F / B / none
F
[3/4] next: u_r+. Enter = start, q = stop

  running u_r+
== UP: press Enter once when the wheel starts turning ==
    up u_l +0.00 u_r +0.02
    up u_l +0.00 u_r +0.04

  mark: up at duty 0.04
    up u_l +0.00 u_r +0.06
    up u_l +0.00 u_r +0.08
    up u_l +0.00 u_r +0.10
    up u_l +0.00 u_r +0.12
    up u_l +0.00 u_r +0.14
    up u_l +0.00 u_r +0.16
    up u_l +0.00 u_r +0.18
    up u_l +0.00 u_r +0.20
    up u_l +0.00 u_r +0.22
    up u_l +0.00 u_r +0.24
    up u_l +0.00 u_r +0.26
    up u_l +0.00 u_r +0.28
    up u_l +0.00 u_r +0.30
    up u_l +0.00 u_r +0.32
    up u_l +0.00 u_r +0.34
    up u_l +0.00 u_r +0.36
    up u_l +0.00 u_r +0.38
    up u_l +0.00 u_r +0.40
== DOWN: press Enter once when the wheel stops ==
    down u_l +0.00 u_r +0.40
    down u_l +0.00 u_r +0.38
    down u_l +0.00 u_r +0.36
    down u_l +0.00 u_r +0.34
    down u_l +0.00 u_r +0.32
    down u_l +0.00 u_r +0.30
    down u_l +0.00 u_r +0.28
    down u_l +0.00 u_r +0.26
    down u_l +0.00 u_r +0.24
    down u_l +0.00 u_r +0.22
    down u_l +0.00 u_r +0.20
    down u_l +0.00 u_r +0.18
    down u_l +0.00 u_r +0.16
    down u_l +0.00 u_r +0.14
    down u_l +0.00 u_r +0.12
    down u_l +0.00 u_r +0.10
    down u_l +0.00 u_r +0.08
    down u_l +0.00 u_r +0.06
    down u_l +0.00 u_r +0.04
    down u_l +0.00 u_r +0.02
== ZERO: command 0 ==
    tail u_l +0.00 u_r +0.00

  mark: tail at duty 0.00
  which wheel turned? L / R / both / none
L
  which way, robot front = +X? F / B / none
B
[4/4] next: u_r-. Enter = start, q = stop

  running u_r-
== UP: press Enter once when the wheel starts turning ==
    up u_l +0.00 u_r -0.02

  mark: up at duty 0.02
    up u_l +0.00 u_r -0.04
    up u_l +0.00 u_r -0.06
    up u_l +0.00 u_r -0.08
    up u_l +0.00 u_r -0.10
    up u_l +0.00 u_r -0.12
    up u_l +0.00 u_r -0.14
    up u_l +0.00 u_r -0.16
    up u_l +0.00 u_r -0.18
    up u_l +0.00 u_r -0.20
    up u_l +0.00 u_r -0.22
    up u_l +0.00 u_r -0.24
    up u_l +0.00 u_r -0.26
    up u_l +0.00 u_r -0.28
    up u_l +0.00 u_r -0.30
    up u_l +0.00 u_r -0.32
    up u_l +0.00 u_r -0.34
    up u_l +0.00 u_r -0.36
    up u_l +0.00 u_r -0.38
    up u_l +0.00 u_r -0.40
== DOWN: press Enter once when the wheel stops ==
    down u_l +0.00 u_r -0.40
    down u_l +0.00 u_r -0.38
    down u_l +0.00 u_r -0.36
    down u_l +0.00 u_r -0.34
    down u_l +0.00 u_r -0.32
    down u_l +0.00 u_r -0.30
    down u_l +0.00 u_r -0.28
    down u_l +0.00 u_r -0.26
    down u_l +0.00 u_r -0.24
    down u_l +0.00 u_r -0.22
    down u_l +0.00 u_r -0.20
    down u_l +0.00 u_r -0.18
    down u_l +0.00 u_r -0.16
    down u_l +0.00 u_r -0.14
    down u_l +0.00 u_r -0.12
    down u_l +0.00 u_r -0.10
    down u_l +0.00 u_r -0.08
    down u_l +0.00 u_r -0.06
    down u_l +0.00 u_r -0.04
    down u_l +0.00 u_r -0.02
== ZERO: command 0 ==
    tail u_l +0.00 u_r +0.00

  mark: tail at duty 0.00
  which wheel turned? L / R / both / none
L
  which way, robot front = +X? F / B / none
F
battery voltage now [V] (- if not measured)
10.38
{
  "ticks": 94564,
  "rows_written": 94564,
  "overruns": 1,
  "dt_ms_mean": 5.000001764146654,
  "dt_ms_max": 8.519315,
  "drive_writes": 94564,
  "drive_clipped": 0,
  "max_abs_u": 0.4,
  "imu_fault_counts": {
    "i2c": 0,
    "all_zero": 0,
    "frozen": 0,
    "gyro_sat": 0,
    "register": 0
  },
  "vbat_after": 10.38
}
  u_l+  start 0.04  stop 0.0 (tail)  marks 1/1  wheel r dir b
  u_l-  start 0.04  stop 0.0 (tail)  marks 1/1  wheel r dir f
  u_r+  start 0.04  stop 0.0 (tail)  marks 1/1  wheel l dir b
  u_r-  start 0.02  stop 0.0 (tail)  marks 1/1  wheel l dir f
done  /home/ryu/esd2026_two_wheel_balancing/logs/runs/2026-12-12-motor-open-loop/m1-scout.csv  (now: python3 tools/check_log.py /home/ryu/esd2026_two_wheel_balancing/logs/runs/2026-12-12-motor-open-loop/m1-scout.csv --rate 200)
supervisor: child exited; child rc 0; pins LOW {12: True, 13: True, 18: True, 19: True} 0.372 ms after detection
```
