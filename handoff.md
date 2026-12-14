# Handoff: 충전 → B30 θ_ref 비교 (−0.9 / +0.05 / +0.7, ±20° × 3) → θ_ref 결정 → 시연 (12-15) 준비 → G1 제거 실험

**Last session close**: 2026-12-14 18:57 (Pi, 종료 커밋은 이 파일과 함께 생성됨)
**상태**: 0.8 · 뒤쪽 −27.5° 확증 실패 (`b26-c1`, 받아 낸 뒤 1.92 s 에 넘어짐). 넘어짐은 ① 못 받아 냄 / ② 받아 낸 뒤 적분 · 기준 이동이 한계에 붙어 밀려 넘어짐 으로 나뉘고 0.8 실패는 ② (가설 G1, B26 3-3). B29 탐색 (0.6, 인용 안 함): θ_ref +0.7 6/6 · +0.05 4/4 통과, +0.05 는 앞 / 뒤 정착 0.295 – 0.31 s 대칭, 5 – 10 s u_i 는 −0.9 (이전 런) 음 → +0.05 ≈ 0 → +0.7 양. 같은 날 baseline A 는 못 돌림. 배터리 마지막 입력 11.50 V — 충전 필요

## 세션 시작의 순서
1. `session_start_time:` · `prompt_time:` 의 `KST` 확인. **`git branch --show-current` 가 `main` 인지 확인** (§7-6)
2. `git log --oneline --all 70a78c7..` 로 커밋을 전부 확인함
3. 이 파일 · `docs/meeting-notes/2026-12-14-1801-b26-rerun-windup-theta-ref.md` · `logs/experiments/2026-12-14-theta-ref-observed-b29.md` 정독 → 시퀀스를 계획으로 보고 → 승인 후 착수

## 다음 작업 시퀀스 (단일)
1. 류시현이 18:01 · 14:41 회의록과 ai-usage 두 행을 검토함
2. 충전 (지켜볼 때만) → 시작 전압 ≥ 11.8 V
3. B30 사전등재: 출력 상한 0.6, θ_ref **−0.9 (A) / +0.05 (Z) / +0.7 (N)** 각 1 런 `--release-steps=20,-20,20,-20,20,-20` (앞 / 뒤 각 n = 3), 순서 A → Z → N, 런마다 ≥ 11.8 V. 지표 = B19 통과 규칙 · ±2° 정착 · overshoot · `release_windup.py` 의 `ui_lim_s` · `shift_lim_s` · `ui_5_10` · `drive_bias --after` · 학생 관찰 (놓은 뒤 흘러가는 방향). 판정 규칙과 판별력 (B29 · 이전 로그로 확인) 은 등재 때 정하고 승인받음
4. 실행 → `check_log` · 분석 → 수치 표 보고 (조건별 mean ± sd)
5. 류시현이 θ_ref 를 정함 (확증된 값만)
6. 시연 설정 (출력 상한 · 각도 · θ_ref, 확증된 조합만) → `docs/demo-procedure.md` 수정 (명령 인자 · 차단 40° · 시작 ≥ 11.8 V · 모터 스위치 ON · 앞 / 뒤 3 m) → 리허설
7. B27 (G1 제거): `--i-sat-freeze` 옵션 (기본 꺼짐) 코드 · 단위 시험 · 결정적 필드 대조 (§5-6) → 등재 → 0.8 · −27.5° 탐색 → A F F A A F 확증 (계획은 회의록 18:16 항목)
8. 보고서 마무리 (문장 단위 대조 §6-8)

## 핵심 진입점
- 분석: `tools/check_log.py <csv> --rate 200` · `tools/release_recovery.py` · `tools/release_windup.py` (놓은 쪽 부호, `ui_5_10`) · `tools/release_phase.py` · `tools/trial_trace.py <csv> --trial K` · `tools/drive_bias.py --after`
- 기록: `logs/experiments/2026-12-14-{max-duty08-b26,balance-sweep-b28,theta-ref-observed-b29}.md`
- 실행 명령 꼴: `python3 -m src.control.pi_loop --drive lgpio --switch on --setup hand-catch --kp 0.1 --ki 0.2 --kv 4.0 --tau-m 0.15 --i-max 0.2 --theta-ref <값> --tilt-plan none --max-duty 0.6 --duration 500 --release-steps=<각도들> --out <경로>` (100 자씩 끊어 줌)

## 확정 (재론 불요)
- 0.8 · −27.5° 확증 실패 (B26) · B28 두 런 VOID, 균형각은 학생 관찰 +0.5 ~ +0.9° 로 대체 (판정 안 함)
- `MOTOR_MAX_DUTY` 0.8 (런마다 `--max-duty`) · 놓기 arm 31.5° · 차단 40° · Kd 0 · AI trailer 없음 · 규칙 r8 · r9
- 확증된 놓기 조합은 아직 0.6 · θ_ref −0.9 · 앞 +20 / +25 / +30° 뿐

## 안전 (구동 전에 반드시 읽음)
- **브랜치 `main` 확인** · **모터 스위치 ON 확인** · 끈 없음 · 손 스위치 한 손 거리 · **앞 · 뒤 3 m 비움** · **시작 전압을 명령 전에 받음**
- θ_ref 를 바꾸면 세울 때 흘러갈 수 있음 · 퓨즈 없음 (시연까지 예외) · arm 상태로 들어 올리지 않음

## 미결 (결정할 사람: 류시현)
- 시연 출력 상한 · 각도 · θ_ref · arm 31.5° 유지 여부
- 미뤄 둔 것: `sweep_log` 시작 뒤 약 6.7 s 의 7.6 ms 간격 · `b26-c1` 감지 → LOW 1.46 ms · 전체 pytest 가 2 분 넘게 안 끝남 (원인 미조사) · IMU θ_g 대조 (14:33 승인, 미실행) · G2 (뒤쪽 와인드업이 더 김)
- 규칙 후보: 이전 22 건 + 이 세션 3 건 (원시 로그 메시지는 도구 필드만 · 「같은 꼴」 전 같은 도구 · 기록 시각도 `date`)
- 가정: +0.05 는 −0.9 와 +0.7 의 가운데 · B30 다음 시연 준비 → G1 순서
