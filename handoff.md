# Handoff: 충전 → 시연 설정 결정 → 시연 바닥 확증 → 리허설 (12-15 시연)

**Last session close**: 2026-12-15 03:56 (노트북, 종료 커밋은 이 파일과 함께 생성됨)
**상태**: 구동 없음 · `src/` 변경 없음. −30° 통과 (`k4a6`) · 넘어짐 (`k4a7`) 갈림을 B31 2-2a 에 기록 (0 지날 때 gyro 121 대 90 dps → 앞쪽 여유 +2.65 대 +1.60° → 되돌아옴 0.96 대 1.77°, 탐색). Kd 0.0025 큰 각도 실험 B34 를 초안 → **탐색으로 낮춤** (판정 규칙 판별력 부족, 류시현 03:56). 시연 뒤 B32 → B34

## 세션 시작의 순서
1. `session_start_time:` · `prompt_time:` 의 `KST` 확인. **`git branch --show-current` 가 `main` 인지 확인** (§7-6)
2. `git log --oneline --all a8a717d..` 로 커밋을 전부 확인함
3. 이 파일 · `docs/meeting-notes/2026-12-15-0215-minus30-split-kd-b34-exploration.md` 정독 → 시퀀스를 계획으로 보고 (첫 프롬프트가 질문이어도) → 승인 후 착수

## 다음 작업 시퀀스 (단일)
1. 류시현이 02:15 · 01:31 · 23:25 · 22:34 · 20:00 · 18:01 · 14:41 회의록과 ai-usage 행을 검토함
2. 충전 (지켜볼 때만) → 시작 ≥ 11.8 V
3. 류시현이 시연 설정 (각도 · 출력 상한 · Kv 4.0 · Kd 0 · θ_ref +0.05) 과 시연 장소 바닥을 정함. 에이전트 권고: ±20° · 0.6
4. 사전등재 덧붙임을 작성 · 승인 · 커밋한 **뒤에** 실행 명령을 보임 → 시연 바닥에서 앞 · 뒤 3 시행씩 확증 → `check_log` · `theta_ref_compare.py --target 20` → 수치 표 보고
5. `docs/demo-procedure.md` 수정 (명령 인자 · 차단 40° · 시작 ≥ 11.8 V · 모터 스위치 ON · 앞 / 뒤 3 m · 10 s 뒤 바로 잡기) → 리허설
6. 시연 뒤: B32 (`jitter.py` 9 – 30 Hz 추가 먼저) → B34 탐색 (0 단계 ±20° · ±25° 부터) → 큰 각도 편차 원인 (H-a 놓는 방식 · H-b 받아 내는 중 손실, 영상) → 보고서 마무리 (§6-8)

## 핵심 진입점
- 분석: `tools/check_log.py <csv> --rate 200` · `tools/theta_ref_compare.py G=a.csv ... --target 20` · `tools/trial_trace.py <csv> --trial K --every 1 --until 1.0` · `tools/catch_features.py <csv> --trial K` (R1 포함) · `tools/kd_replay.py <csv> --trial K --kd 0.0025` · `tools/r1_discrim.py R1:fall ...`
- 기록: `logs/experiments/2026-12-14-speed-loop-ablation-b31.md` (2-2 · 2-2a) · `2026-12-15-kd-large-angle-b34.md` (탐색) · `2026-12-14-kd-confirm-b32.md`
- 명령 꼴: `python3 -m src.control.pi_loop --drive lgpio --switch on --setup hand-catch --kp 0.1 --ki 0.2 --kd 0 --kv 4.0 --tau-m 0.15 --i-max 0.2 --theta-ref 0.05 --tilt-plan none --max-duty 0.6 --duration 500 --release-steps=<각도들> --out <경로>` (100 자씩 4 행)

## 확정 (재론 불요)
- θ\* = +0.05 (류시현 12-14 23:09) · 시연 Kd 0 (12-14 12:10) · `b31-k4a5` · `k4a6` VOID · `b31-k4a3` 는 −30° 갈림 분석에서 제외 (02:16)
- u < 0 = 뒤 구동 (코드 · 로그 · 학생 관찰 02:23 일치) · B34 는 탐색 · 인용 안 함 (03:56)
- Kv 4.0 · τ_m 0.15 · `REF_SHIFT_MAX_DEG` 1.0° 는 B12 가정값 · `MOTOR_MAX_DUTY` 0.8 · 놓기 arm 31.5° · 차단 40° · AI trailer 없음 · 규칙 r8 · r9

## 안전 (구동 전에 반드시 읽음)
- **브랜치 `main`** · **모터 스위치 ON** · 끈 없음 · 손 스위치 한 손 거리 · **앞 · 뒤 3 m** · 시작 전압을 명령 전에 받음 (±20° 초과는 ≥ 11.8 V)
- 넘어짐은 받아 낸 뒤 1 – 3 s 천천히 흘러간 뒤 갑자기 옴 · 학생이 실행한 런은 메타 인자를 계획과 먼저 대조

## 미결 (결정할 사람: 류시현)
- 시연 설정 · 시연 바닥 · 출력 상한 0.9 (에이전트: 시연 전에는 안 올림)
- 큰 각도 편차 H-a · H-b · H1 – H3 · 이동 한계 · u_i 한계 · Kp · i_max 제거 · τ_m · 상보 필터 τ 재측정
- 미뤄 둔 것: `sweep_log` 7.6 ms · `b26-c1` LOW 1.46 ms · 전체 pytest 2 분 초과 · IMU θ_g 대조 · G2 · 오프라인 v̂
- 규칙 후보: 이전 34 건 + 이 세션 2 건 (유효 시행 조건도 등재 전 기존 자료로 확인 · 번호로 가리킨 런의 해석을 첫 줄에)
