# Handoff: 시연 (12-15) 준비 — 0.6 에서 20 · 25 · 30° 놓기 확증 완료. 충전 → B21 재실행 → 시연 설정 · 절차 · 리허설 · 보고서

**Last session close**: 2026-12-14 08:59 (Pi, 종료 커밋은 이 파일과 함께 생성됨)
**상태**: B17 (20°) · B18 (25°) · B19 (30°) 모두 0.6 에서 3/3 확증 (baseline 없음). B20 자유 외란 탐색에서 뒤쪽 출력 치우침 발견 → 기존 로그로 Ki 0.2 런에만 있음 (26/26) 을 확인, 가설 H4 (적분 잔류). B21 (H4 제거 실험) 은 충전 전 A · C 만 돌고 C 시행 3 이 뒤로 넘어져 판정 불가 (H4 약해짐). 배터리 11.56 V (충전 필요). `refactoring` 은 그대로 (병합은 시연 뒤)

## 세션 시작의 순서
1. `session_start_time:` · `prompt_time:` 의 `KST` 확인. **`git branch --show-current` 가 `main` 인지 확인** (구동은 `main` 코드로만)
2. `git log --oneline --all 4a9ede3..` 로 커밋을 전부 확인함
3. 이 파일 · `docs/meeting-notes/2026-12-14-0759-release-b17-b19-free-push-b20-h4-b21.md` · `logs/experiments/2026-12-14-integral-residue-b21.md` 정독 → 시퀀스를 계획으로 보고 → 승인 후 착수

## 다음 작업 시퀀스 (단일)
1. 류시현이 이 세션 회의록을 검토하고 ai-usage 행의 회의록 칸을 확인함
2. (Pi, `main`) 지켜보며 충전 (≥ 12.1 V, 전압 기록) → B21 재실행 A → C → B (`b21-a2` · `b21-c2` · `b21-b`, 실험 기록 1-1 절). C 는 `--release-steps=-20,-20,-20` (등호 필수), 뒤쪽 3 m 비움. 조건마다 첫 넘어짐에서 멈추고 보고
3. 류시현이 시연 설정을 정함 (에이전트 권고 20° · 0.6) → `docs/demo-procedure.md` 4 – 6 절 · 3 절 차단각 35 → 40° · 「arm 상태로 들어 올리지 않음」 → 충전 상태로 리허설 1 회
4. 보고서 초안 (`docs/writing-guide.md` 먼저 읽음, 수치는 실험 기록, AI 고지는 `docs/ai-usage.md`) — 기기 없이 가능
5. 시연 뒤: 적분 · 속도 루프 개선 계획 (B21 결과 근거) · `refactoring` 3 층 분리 · 병합 (이전 handoff 의 4 · 5 단계)

## 핵심 진입점
- 실행 (`main`): `python3 -m src.control.pi_loop --drive lgpio --switch on --setup hand-catch \` ` --kp 0.1 --ki 0.2 --kv 4.0 --tau-m 0.15 --i-max 0.2 --theta-ref -0.9 \` ` --tilt-plan none --max-duty 0.6 --release-steps 20,20,20 --duration 300 --out <폴더>/<이름>` (폴더는 먼저 `mkdir -p`)
- 분석: `tools/check_log.py <csv> --rate 200` · `tools/release_recovery.py <csv>` · `tools/drive_bias.py <csv>... [--after]` (조용한 구간 치우침 · 외란 뒤 잔류)
- 한계: `hw/limits.py` (`MOTOR_MAX_DUTY` 0.6 · `FALL_ANGLE_DEG` 40) + `pi_loop.py:78-83` (놓기 arm 30°)

## 확정 (재론 불요)
- 0.6 에서 20 · 25 · 30° 놓기 확증 (B17 · B18 · B19) · B14 런 A (0.45 · 10°) 확증
- 실험 전압 하한 11.50 V (류시현 08:02) · 시연 시작 전압 ≥ 12.1 V · B21 은 충전 뒤 재실행 (류시현 08:54)
- 이전 확정 유지: 차단 40° (r7) · 놓기 arm 30° · 상한 0.6 · θ_ref −0.9 · Kp 0.1 · `MOTOR_SIGN (-1, -1)` · 한계 상수 `hw/limits.py` · AI trailer 없음

## 안전 (구동 전에 반드시 읽음)
- **브랜치 `main` 확인** · 끈 없음 · 몸체 위쪽만 잡음 · 손 스위치 한 손 거리 · 달려 나가는 쪽 3 m · 반대쪽 2 m 비움 (쫓아가지 않음)
- **arm 상태로 들어 올리지 않음** (v̂ · u_i 가 상한까지 쌓임, b20-1). 25° 이상은 천천히 기울임 — 손에서 넘어지면 `gyro_sat` 가 잠겨 그 런은 다시 arm 안 됨 (q 로 끝냄)
- 출력 0.6 · 퓨즈 · 전류 제한 없음 (MDD3A 연속 3 A · 5 s 미만 5 A). 충전은 지켜볼 때만. 저전압은 **시작 검사만** 9.9 V

## 미결 (결정할 사람: 류시현)
- 시연 설정 (10° · 0.45 / 20° · 0.6 / 25° · 0.6 / 30° · 0.6, 권고 20° · 0.6) · 시연 외란 형태 (자유 외란은 탐색만)
- 뒤쪽 치우침 원인 (H4 약해짐, H2 등) — B21 재실행 뒤 · 개선책은 시연 뒤
- 규칙 개정 후보: 이 세션 4 건 + 이전 세션 후보 · 3 층 분리 · 병합 조건 · ROS 2 · 실행 중 저전압 차단
- 가정: B21 설계 (조건 · 순서 · R1 · R2 · M) · B20 사건 경계 · 0 단계 조용한 구간 정의 · τ_m 0.15 · 기준각 이동 ±1.0° · Kv 4.0 · i_max 0.2
