# Handoff: 리허설(확증 세기) → 절차서 → 시연 15:00 (12-15) → 시연 뒤 0.9 상한 시험

**Last session close**: 2026-12-15 10:28 (노트북)
**상태**: 시연 준비는 지난 세션에서 멈춰 있음 (리허설 1 회 더 · 절차서 · 시연). 이 세션은 **코드 정리 전용**으로, `refactoring` 브랜치를 현재 `main` 위에 새로 만들고
옛 6 커밋을 cherry-pick 했음 (`3f13451`, push 완료). **`main` 은 한 줄도 바뀌지 않았고 시연 설정 · 코드는 그대로임.**

## 세션 시작의 순서
1. `session_start_time:` · `prompt_time:` 의 `KST` 확인. **`git branch --show-current` 가 `main` 인지 확인** (§7-6) — 구동은 `main` 에서만
2. `git log --oneline c1c7387..` 로 커밋을 전부 확인하고 `git status` 로 미커밋 `logs/runs/` 가 있는지 먼저 봄
3. 이 파일 · `docs/meeting-notes/2026-12-15-0825-b35-confirm-demo-code.md` · `logs/experiments/2026-12-15-demo-confirm-b35.md` §2–4 정독 → 시퀀스를 계획으로 보고 → 승인 후 착수

## 다음 작업 시퀀스 (단일)
1. 시연 장소가 B30 이후 장소와 같은지 학생에게 확인 (다르면 그 장소에서 아래를 먼저 함, §4-8)
2. **같은 세기 (5–10°, 8–10 회/60 s) 로 리허설 1 회 더** (아래 시연 명령, `--out demo-3`) → 결과 보고 → 승인 (장소가 다르면 1 회 더)
3. `docs/demo-procedure.md` 고침 (설정 · 시연 명령 · ≥11.8 V 학생 직접 잼 · 미는 세기 5–10° 명시 · 앞/뒤 3 m · 차단 40° · 자유 외란만 · 점검표) → 문구 확인 → 커밋
4. 시연 15:00 → 기록 (§6-1)
5. 시연 뒤: 0.9 상한 시험 사전등재 (`demo-2` 의 즉흥 0.8 시도는 사전등재가 아니므로 새로 등재) → B34 1 단계 → B32 → 보고서
6. 시연 뒤: `refactoring` 을 Pi 에서 전체 pytest (150 통과 기대) · 모터 입회 `--drive lgpio` 짧은 실행 · 핀 신호 확인 → `main` 병합 판단

## 핵심 진입점
- 분석: `tools/check_log.py <csv> --rate 200` · `tools/release_recovery.py --band 2 --hold 1.5` · `tools/theta_ref_compare.py` · `tools/push_recovery.py` · `tools/jitter.py`
- 기록: `logs/experiments/2026-12-15-demo-confirm-b35.md` (§2·§3 확증, §4 리허설) · 로그: `logs/runs/2026-12-15-demo-confirm-b35/` · `logs/runs/2026-12-15-demo/` (리허설)
- **시연 명령** (`--setup hand-catch`). `--out` 만 바꿔 반복 (`demo-1`·`demo-2` 는 이미 씀, 다음은 `demo-3`):
  `python3 -m src.control.pi_loop --drive lgpio --switch on --setup hand-catch \`
  `--kp 0.1 --ki 0.2 --kd 0.0025 --kv 4.0 --tau-m 0.15 --i-max 0.2 --theta-ref 0.05 \`
  `--tilt-plan none --max-duty 0.6 --duration 150 --free-s 60 --demo \`
  `--out logs/runs/2026-12-15-demo/demo-3`

## 확정 (재론 불요)
- 시연 설정 **Kd 0.0025 · 상한 0.6 · θ_ref +0.05 · Kv 4.0 확정** (B35 R1·R2 확증, 류시현 08:43) · 자유 외란만 · 15:00
- 리허설 `demo-1`·`demo-2` 는 B35 보다 **센 밂**에서 둘 다 넘어짐 (`gyro_sat`) — 확증 범위 (5–10°) 밖이라 확정을 뒤집지 않음. **시연 밂은 5–10° 로 제한**
- 시연 모드는 질문 · 전압 입력만 생략 (학생이 직접 잼) · `MOTOR_MAX_DUTY` 0.8 · arm 31.5° · 차단 40° · AI trailer 없음 · 규칙 r9
- 브랜치: `main` = 시연용 (`c1c7387` + 이 세션 기록) · `refactoring` = 코드 정리 (`3f13451`) · `refactoring-r1` = 옛 브랜치 아카이브 (`2eec6f0`, 12-14 회의록 SHA 유지). **force-push 금지**
- 리팩터링 6 커밋은 노트북에서 필드 단위 대조 통과 (커밋마다 차이 0, 통제 2 종 통과, 150 통과 · 1 건너뜀) — `tools/refactor_compare.py` 로 재현 가능

## 안전 (구동 전에 반드시 읽음)
- **브랜치 `main`** · **모터 스위치 ON** · 끈 없음 · 손 스위치 한 손 거리 · **앞 · 뒤 3 m** · 시작 전압 ≥ 11.8 V (`--demo` 는 묻지 않으므로 학생이 직접 잼)
- **미는 세기 5–10° 를 넘기지 않음** (리허설에서 더 센 밂에 두 번 다 넘어짐, `gyro_sat`)
- 학생이 실행한 런은 메타 인자 · 시작 전압을 계획과 먼저 대조 · 넘어질 때 로봇을 따라가지 않음

## 미결 (결정할 사람: 류시현)
- 시연 장소가 B30 이후 장소와 같은지 · 5–10° 세기 리허설 1 회 더의 결과
- 0.9 상한 시험 시점 (에이전트: 시연 뒤) · `x2` 의도 · `x1` 전압 12.16 대 11.83 · `x1` – `x9` 소리 / 떨림
- `refactoring` 병합 조건 (에이전트 권고: Pi 전체 시험 + 모터 입회 핀 신호 뒤) · `run()` 3 층 분리 · `loop_bench.py`·`serial_link.py` 보관 여부
- 미뤄 둔 것: `sweep_log` 7.6 ms · `b26-c1` LOW 1.46 ms · IMU θ_g 대조 · G2 · 오프라인 v̂ · 큰 각도 가설 이름 정리
- 규칙 후보: 이전 41 건 + 이 세션 4 건 (시험 보조물을 저장소에 · 브랜치 전환 시 규칙 판 확인 · 가짜 시계 전에 같은 코드 두 번 · 시험을 못 돌리는 기기의 결과 표기)
