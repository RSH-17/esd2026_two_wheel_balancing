# Handoff: 충전 → B34 1 단계 6 런 → 시연 설정 확증 → 리허설 (12-15 시연)

**Last session close**: 2026-12-15 04:30 (Pi, 종료 커밋은 이 파일과 함께 생성됨)
**상태**: `src/` 변경 없음. B34 를 시연 전에 전부 실행하기로 함 (류시현 04:10, 1-7). 0 단계 `b34-x1` (±20°) · `b34-x2` (±30°, 계획 ±25° · 시작 11.78 V 로 이탈) 모두 넘어짐 0 · `d_corr` +1.00 (탐색 · 인용 안 함). 배터리 11.75 V

## 세션 시작의 순서
1. `session_start_time:` · `prompt_time:` 의 `KST` 확인. **`git branch --show-current` 가 `main` 인지 확인** (§7-6)
2. `git log --oneline --all 3a7f05b..` 로 커밋을 전부 확인함
3. 이 파일 · `docs/meeting-notes/2026-12-15-0407-b34-stage0-kd-large-angle.md` 정독 → 시퀀스를 계획으로 보고 → 승인 후 착수

## 다음 작업 시퀀스 (단일)
1. 류시현이 04:07 · 02:15 · 01:31 · 23:25 · 22:34 · 20:00 · 18:01 · 14:41 회의록과 ai-usage 행을 검토함
2. **`MOTOR_MAX_DUTY` 0.9 논의 (류시현 04:32 지시)**: 04:26 에 `hw/limits.py` 가 0.9 로 바뀐 경위 · 의도를 듣고 (에이전트가 `3ffbd7c` 에 섞어 push → `0.8` 로 되돌림), 올릴지는 계획 승인 대상 (§3-2)
3. 류시현에게 받음: `x2` 이탈 (±30° · 11.78 V) 의도 · `x1` 시작 전압 (12.16 대 메타 11.83) · `x1` · `x2` 소리 / 떨림 관찰 · **시연 준비 시작 시각** → B34 2 절에 적음
4. 충전 (지켜볼 때만) → 시작 ≥ 11.8 V
5. B34 1 단계 `-30,30` 6 런 `b34-d0a → d2a → d2b → d0b → d0c → d2c` 를 한 충전 구간에서, 런마다 명령 · 중단 기준 제시 → 학생 실행 → 메타 대조 · `check_log` · `catch_features` · `jitter.py` · `theta_ref_compare.py --target 30` → 수치 표 보고. 시연 준비 시각이 되면 멈춤
6. 류시현이 시연 설정 · 바닥을 정함 (에이전트 권고 ±20° · 0.6 · Kd 0) → 사전등재 덧붙임 작성 · 승인 · 커밋 **뒤** 확증 3 시행씩 → 수치 표
7. `docs/demo-procedure.md` 수정 (명령 인자 · 차단 40° · ≥ 11.8 V · 모터 스위치 ON · 앞 / 뒤 3 m) → 리허설
8. 시연 뒤: B32 (`jitter.py` 9 – 30 Hz 추가 먼저, B34 raw 로그에도 계산) → 큰 각도 편차 원인 → 보고서 (§6-8)

## 핵심 진입점
- 분석: `tools/check_log.py <csv> --rate 200` · `tools/catch_features.py <csv> --trial K` · `tools/jitter.py <csv>` (`d_corr`) · `tools/theta_ref_compare.py G=a.csv ... --target 30` · `tools/kd_replay.py`
- 기록: `logs/experiments/2026-12-15-kd-large-angle-b34.md` (1-7 · 2 · 3 절) · `2026-12-14-speed-loop-ablation-b31.md` 2-2a
- 로그: `logs/runs/2026-12-15-kd-large-angle-b34/`
- 명령 꼴 (1 단계, D0 은 `--kd 0`, 4 행):
  `python3 -m src.control.pi_loop --drive lgpio --switch on --setup hand-catch \`
  `--kp 0.1 --ki 0.2 --kd 0.0025 --kv 4.0 --tau-m 0.15 --i-max 0.2 --theta-ref 0.05 \`
  `--tilt-plan none --max-duty 0.8 --duration 500 --release-steps=-30,30 \`
  `--out logs/runs/2026-12-15-kd-large-angle-b34/b34-d2a`

## 확정 (재론 불요)
- B34 는 탐색 · 인용 안 함 (03:56) · 시연 전 실행 (04:10) · 시연 설정 Kd 0 (12-14 12:10) · θ\* = +0.05 (12-14 23:09)
- u < 0 = 뒤 구동 · `b31-k4a5` · `k4a6` VOID · `b31-k4a3` 는 −30° 분석 제외
- Kv 4.0 · τ_m 0.15 · 이동 한계 1.0° 는 가정값 · `MOTOR_MAX_DUTY` 0.8 · arm 31.5° · 차단 40° · AI trailer 없음 · 규칙 r9

## 안전 (구동 전에 반드시 읽음)
- **브랜치 `main`** · **모터 스위치 ON** · 끈 없음 · 손 스위치 한 손 거리 · **앞 · 뒤 3 m** · 시작 전압을 명령 전에 받음 (≥ 11.8 V)
- 학생이 실행한 런은 메타 인자 · 시작 전압을 계획과 먼저 대조 · 프레임 / 배선 손상이면 멈춤 (1-7)

## 미결 (결정할 사람: 류시현)
- 시연 준비 시각 · 시연 설정 · 바닥 · 출력 상한 0.9 (에이전트: 시연 전에는 안 올림)
- 큰 각도 편차 H-a · H-b · 뒤쪽 H1 – H3 (이름이 실험마다 다름, 보고서 전에 정리) · 이동 / u_i 한계
- 미뤄 둔 것: `sweep_log` 7.6 ms · `b26-c1` LOW 1.46 ms · pytest 2 분 초과 · IMU θ_g 대조 · G2 · 오프라인 v̂
- 규칙 후보: 이전 36 건 + 이 세션 3 건 (명령 없이 실행한 런은 메타 대조를 먼저 · 말한 전압과 메타 입력이 다르면 확인 · `git add -A` 금지, 이름으로 스테이징 뒤 `git status` 확인)
