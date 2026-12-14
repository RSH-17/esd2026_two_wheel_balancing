# Handoff: 시연 (12-15) 준비 — 보고서 초안 작성됨. 충전 → B21 재실행 → 시연 설정 · 절차 · 리허설 → 보고서 빈칸

**Last session close**: 2026-12-14 11:48 (host PC, 종료 커밋은 이 파일과 함께 생성됨)
**상태**: `docs/report/draft.md` 초안 작성 (`d0e6ac5` · `9df4d1b`) — 대표 수치 B17 20° 0.51 ± 0.22 s · B17–B19 3/3 · B14 3/3 대 1/3, 한계 12 개 (Kd 미시험 포함). 기기 작업 (충전 · B21 · 시연 설정) 은 이 세션에서 하지 않음. 배터리는 직전 11.56 V (충전 필요). `refactoring` 은 그대로 (병합은 시연 뒤)

## 세션 시작의 순서
1. `session_start_time:` · `prompt_time:` 의 `KST` 확인. **`git branch --show-current` 가 `main` 인지 확인** (구동은 `main` 코드로만)
2. `git log --oneline --all 9df4d1b..` 로 커밋을 전부 확인함
3. 이 파일 · `docs/meeting-notes/2026-12-14-0908-report-draft-control-law.md` · `logs/experiments/2026-12-14-integral-residue-b21.md` 정독 → 시퀀스를 계획으로 보고 → 승인 후 착수

## 다음 작업 시퀀스 (단일)
1. 류시현이 직전 두 회의록 (07:59 · 09:08) · ai-usage 행 · `docs/report/draft.md` 를 검토함
2. (Pi, `main`) 지켜보며 충전 (≥ 12.1 V, 전압 기록) → B21 재실행 A → C → B (`b21-a2` · `b21-c2` · `b21-b`, 실험 기록 1-1 절). C 는 `--release-steps=-20,-20,-20` (등호 필수), 뒤쪽 3 m 비움. 조건마다 첫 넘어짐에서 멈추고 보고
3. 류시현이 시연 설정을 정함 (에이전트 권고 20° · 0.6) → `docs/demo-procedure.md` 4 – 6 절 · 3 절 차단각 35 → 40° · 「arm 상태로 들어 올리지 않음」 → 충전 상태로 리허설 1 회
4. 보고서: `[미측정]` (B21 · 5-4 시연) · `[학생 기입]` (치수 · 질량 · 바퀴 지름 · 배터리 · 고지 형식) · 그림 3 개를 채움. 수치를 고치면 `grep` 으로 모든 곳을 함께 고침 (`docs/writing-guide.md` §5)
5. 시연 뒤: 적분 · 속도 루프 개선 계획 (B21 근거) + Kd 비교 (20° 놓기, Kd 0 대 Kd > 0, n = 3) · `refactoring` 3 층 분리 · 병합

## 핵심 진입점
- 실행 (`main`): `python3 -m src.control.pi_loop --drive lgpio --switch on --setup hand-catch \` ` --kp 0.1 --ki 0.2 --kv 4.0 --tau-m 0.15 --i-max 0.2 --theta-ref -0.9 \` ` --tilt-plan none --max-duty 0.6 --release-steps 20,20,20 --duration 300 --out <폴더>/<이름>` (폴더는 먼저 `mkdir -p`)
- 분석: `tools/check_log.py <csv> --rate 200` · `tools/release_recovery.py <csv>` · `tools/drive_bias.py <csv>... [--after]`
- 한계: `hw/limits.py` (`MOTOR_MAX_DUTY` 0.6 · `FALL_ANGLE_DEG` 40) + `pi_loop.py:78-83` (놓기 arm 30°)
- 보고서: `docs/report/draft.md` (규칙 `docs/writing-guide.md`)

## 확정 (재론 불요)
- 0.6 에서 20 · 25 · 30° 놓기 확증 (B17 · B18 · B19) · B14 런 A (0.45 · 10°) 확증
- 보고서의 속도 루프 표현: 「10° 에서 baseline 대비 효과, 큰 각도에서 기여는 미분리」 · Kd 는 「미시험」 으로 씀 (류시현 09:28 · 11:48)
- 실험 전압 하한 11.50 V · 시연 시작 전압 ≥ 12.1 V · B21 은 충전 뒤 재실행 (류시현 08:02 · 08:54)
- 이전 확정 유지: 차단 40° (r7) · 놓기 arm 30° · 상한 0.6 · θ_ref −0.9 · Kp 0.1 · `MOTOR_SIGN (-1, -1)` · 한계 상수 `hw/limits.py` · AI trailer 없음

## 안전 (구동 전에 반드시 읽음)
- **브랜치 `main` 확인** · 끈 없음 · 몸체 위쪽만 잡음 · 손 스위치 한 손 거리 · 달려 나가는 쪽 3 m · 반대쪽 2 m 비움 (쫓아가지 않음)
- **arm 상태로 들어 올리지 않음** (v̂ · u_i 가 상한까지 쌓임, b20-1). 25° 이상은 천천히 기울임 — 손에서 넘어지면 `gyro_sat` 가 잠겨 그 런은 다시 arm 안 됨 (q 로 끝냄)
- 출력 0.6 · 퓨즈 · 전류 제한 없음 (MDD3A 연속 3 A · 5 s 미만 5 A). 충전은 지켜볼 때만. 저전압은 **시작 검사만** 9.9 V

## 미결 (결정할 사람: 류시현)
- 시연 설정 (권고 20° · 0.6) · 시연 외란 형태 (자유 외란은 탐색만)
- 보고서: 30 s 정지 균형 RMS 를 기존 로그로 계산할지 (새 계획) · 그림 작성 방법 · 최종 형식 (Markdown 유지 / LaTeX · Word)
- 뒤쪽 치우침 원인 (H4 약해짐, H2 등) — B21 재실행 뒤 · 개선책은 시연 뒤
- 규칙 개정 후보: 이 세션 1 건 (보고서 수치 대조는 문장 단위) + 이전 후보 · 3 층 분리 · 병합 조건 · ROS 2 · 실행 중 저전압 차단
- 가정: 보고서 절 구성 · 대표 수치 3 개 · B21 설계 · τ_m 0.15 · 기준각 이동 ±1.0° · Kv 4.0 · i_max 0.2
