# Handoff: 충전 → 시연 설정 결정 → 시연 바닥 확증 → 리허설 (12-15 시연)

**Last session close**: 2026-12-15 02:06 (Pi, 종료 커밋은 이 파일과 함께 생성됨)
**상태**: Kv 4.0 · θ_ref +0.05 를 ±20° · ±25° · ±30° (상한 0.6 / 0.8) 로 학생이 실행함, 사전등재 없음 · 탐색 · 인용 안 함 (B31 기록 2-2 절, `c90cb15`). ±20° · 0.6 은 6/6 통과 (11.95 V). −25° · +30° (0.6), −30° 1 회 (0.8) 넘어짐. 마지막 시작 전압 11.54 V. `src/` 변경 없음

## 세션 시작의 순서
1. `session_start_time:` · `prompt_time:` 의 `KST` 확인. **`git branch --show-current` 가 `main` 인지 확인** (§7-6)
2. `git log --oneline --all c90cb15..` 로 커밋을 전부 확인함
3. 이 파일 · `docs/meeting-notes/2026-12-15-0131-b31-kv4-angle-sweep-post-hoc.md` · B31 기록 2-2 절 정독 → 시퀀스를 계획으로 보고 (첫 프롬프트가 질문이어도) → 승인 후 착수

## 다음 작업 시퀀스 (단일)
1. 류시현이 01:31 · 23:25 · 22:34 · 20:00 · 18:01 · 14:41 회의록과 ai-usage 행을 검토함
2. 충전 (지켜볼 때만) → 시작 ≥ 11.8 V
3. 류시현이 시연 설정 (각도 · 출력 상한 · Kv 4.0 · Kd 0 · θ_ref +0.05) 과 시연 장소 바닥을 정함. 에이전트 권고: ±20° · 0.6
4. 사전등재 덧붙임을 작성 · 승인 · 커밋한 **뒤에** 실행 명령을 보임 → 시연 바닥에서 앞 · 뒤 3 시행씩 확증 → `check_log` · `theta_ref_compare.py --target 20` → 수치 표 보고
5. `docs/demo-procedure.md` 수정 (명령 인자 · 차단 40° · 시작 ≥ 11.8 V · 모터 스위치 ON · 앞 / 뒤 3 m · 10 s 뒤 바로 잡기) → 리허설
6. 시연 뒤: 큰 각도 갈림 (받아 낸 직후 e 위치) 원인 계획 — 출력 상한 · u_i 한계 · `REF_SHIFT_MAX_DEG` 를 하나씩 · B31 정식 · B32 · B27 · 보고서 마무리 (§6-8)

## 핵심 진입점
- 분석: `tools/check_log.py <csv> --rate 200` · `tools/theta_ref_compare.py G=a.csv ... --target 20` · `tools/window_terms.py <csv> --trial K --win 0.25` · `tools/trial_trace.py <csv> --trial K --every 8 --until 2.0`
- 기록: `logs/experiments/2026-12-14-speed-loop-ablation-b31.md` (2-1 · 2-2) · `...-theta-ref-compare-b30.md`
- 명령 꼴: `python3 -m src.control.pi_loop --drive lgpio --switch on --setup hand-catch --kp 0.1 --ki 0.2 --kd 0 --kv 4.0 --tau-m 0.15 --i-max 0.2 --theta-ref 0.05 --tilt-plan none --max-duty 0.6 --duration 500 --release-steps=<각도들> --out <경로>` (100 자씩 4 행)

## 확정 (재론 불요)
- θ\* = +0.05 (류시현 12-14 23:09) · 12-15 01:34 – 02:03 런 8 개는 테스트용 탐색 (류시현 01:56) · `b31-k4a5` · `k4a6` VOID
- Kv 4.0 · τ_m 0.15 · `REF_SHIFT_MAX_DEG` 1.0° 는 B12 가정값. Kv 를 올려도 이동 한계는 그대로 (`balance_core.py:94-97`)
- `MOTOR_MAX_DUTY` 0.8 (런마다 `--max-duty`) · 놓기 arm 31.5° · 차단 40° · AI trailer 없음 · 규칙 r8 · r9

## 안전 (구동 전에 반드시 읽음)
- **브랜치 `main`** · **모터 스위치 ON** · 끈 없음 · 손 스위치 한 손 거리 · **앞 · 뒤 3 m** · 시작 전압을 명령 전에 받음 (±20° 초과는 ≥ 11.8 V)
- 넘어짐은 받아 낸 뒤 1 – 3 s 천천히 흘러간 뒤 갑자기 옴 · 학생이 실행한 런은 메타 인자를 계획과 먼저 대조

## 미결 (결정할 사람: 류시현)
- 시연 설정 · 시연 바닥 · 출력 상한 0.9 (에이전트: 시연 전에는 안 올림, `hw/limits.py` 변경은 계획 승인 대상)
- 큰 각도 갈림의 원인 · H1 – H3 · i_max 제거 · Kv 탐색 · τ_m · 상보 필터 τ 재측정
- 미뤄 둔 것: `sweep_log` 7.6 ms · `b26-c1` LOW 1.46 ms · 전체 pytest 2 분 초과 · IMU θ_g 대조 · G2 · 오프라인 v̂
- 규칙 후보: 이전 32 건 + 이 세션 2 건 (등재 커밋 뒤 명령 제시 · 다음 런 전 전압 하한 알림)
