# Handoff: 충전 → B31 Kv 4.0 −20° 확인 → 시연 설정 결정 → 시연 바닥 확증 → 리허설 (12-15 시연)

**Last session close**: 2026-12-15 01:25 (host PC, 종료 커밋은 이 파일과 함께 생성됨)
**상태**: B31 Kv 0 탐색의 −20° 넘어짐 3 건을 분석해 기록 2-1 절에 덧붙임 (`a8be230`, 인용 안 함): 받아 낼 때 u_i 가 −0.2 한계에 차고 e 가 놓은 쪽에 머물러 u 가 상한까지 커짐. Kv 4.0 바닥 런은 앞 · 뒤 모두 반대편으로 기욺. 원인 (H1 – H3) 미확정. 구동 없음 · `src/` 변경 없음

## 세션 시작의 순서
1. `session_start_time:` · `prompt_time:` 의 `KST` 확인. **`git branch --show-current` 가 `main` 인지 확인** (§7-6)
2. `git log --oneline --all a8be230..` 로 커밋을 전부 확인함
3. 이 파일 · `docs/meeting-notes/2026-12-14-2325-b31-backward-fall-analysis-control-law.md` · `logs/experiments/2026-12-14-speed-loop-ablation-b31.md` 2 · 2-1 절 정독 → 시퀀스를 계획으로 보고 (첫 프롬프트가 질문이어도) → 승인 후 착수

## 다음 작업 시퀀스 (단일)
1. 류시현이 23:25 · 22:34 · 20:00 · 18:01 · 14:41 회의록과 ai-usage 행을 검토함
2. 충전 (지켜볼 때만) → 시작 ≥ 11.8 V
3. B31 덧붙임 1-4 작성 · 승인 · 커밋: Kv 4.0 · θ_ref +0.05 · 0.6 · `--release-steps=-20,...` · 바닥 (B31 탐색과 같은 장소인지 런 전에 확인 §4-8). 보는 것: 넘어짐 · B19 통과 · 받아 낸 뒤 u_i 가 −0.2 에서 풀리는지 · 0.25 – 0.75 s e 부호 (`window_terms.py`). 런 이름 · 시행 수는 덧붙임에서 정함 (류시현 01:25 「Kv 4.0으로 기준각 0.05의 -20도에 대해 정상 동작하는지 확인」)
4. 학생이 실행 → meta 인자를 계획과 대조 → `check_log` · `theta_ref_compare.py --target 20` · `window_terms.py` → 수치 표 보고 (문서화는 승인 뒤)
5. 류시현이 시연 설정을 정함 (θ_ref +0.05 · Kv · Kd · 출력 상한 · 각도) 과 시연 장소 바닥을 알려 줌 → 시연 바닥에서 앞 · 뒤 3 시행씩 확증 (사전등재 덧붙임 먼저)
6. `docs/demo-procedure.md` 수정 (명령 인자 · 차단 40° · 시작 ≥ 11.8 V · 모터 스위치 ON · 앞 / 뒤 3 m · 10 s 뒤 바로 잡기) → 리허설
7. 시연 뒤: B31 정식 · B32 · B27 (G1 제거) · i_max 제거 실험 계획 · 보고서 마무리 (문장 단위 대조 §6-8)

## 핵심 진입점
- 분석: `tools/check_log.py <csv> --rate 200` · `tools/theta_ref_compare.py G=a.csv,b.csv ... --target 20` (n < 3 의 R2 문자열은 판정에 쓰지 말 것) · `tools/window_terms.py <csv> --trial K --win 0.25` · `tools/trial_trace.py <csv> --trial K --every 8 --until 1.0`
- 기록: `logs/experiments/2026-12-14-{speed-loop-ablation-b31,theta-ref-compare-b30,balance-angle-b33}.md`
- 명령 꼴: `python3 -m src.control.pi_loop --drive lgpio --switch on --setup hand-catch --kp 0.1 --ki 0.2 --kd 0 --kv 4.0 --tau-m 0.15 --i-max 0.2 --theta-ref 0.05 --tilt-plan none --max-duty 0.6 --duration 500 --release-steps=<각도들> --out <경로>` (100 자씩 4 행, 끝에 `\`)

## 확정 (재론 불요)
- θ\* = +0.05 (류시현 12-14 23:09) · B31 t1 – t5 는 탐색 · 2-1 절 분석도 인용 안 함
- Kv 4.0 · τ_m 0.15 는 장난감 모델에서 나온 가정값 (B12, 류시현 12-13 14:06 승인), 실물에서 바꿔 본 적 없음
- `MOTOR_MAX_DUTY` 0.8 (런마다 `--max-duty`) · 놓기 arm 31.5° · 차단 40° · AI trailer 없음 · 규칙 r8 · r9

## 안전 (구동 전에 반드시 읽음)
- **브랜치 `main`** · **모터 스위치 ON** · 끈 없음 · 손 스위치 한 손 거리 · **앞 · 뒤 3 m** · 시작 전압을 명령 전에 받음
- 넘어짐은 느리게 한쪽으로 굴러간 뒤 갑자기 옴 (u_i · 기준 이동 한계 → 출력 상한, arm 뒤 1.5 – 3.2 s) · 학생이 실행한 런은 메타 인자를 계획과 먼저 대조

## 미결 (결정할 사람: 류시현)
- 시연 설정 · 시연 장소 바닥 · arm 31.5° 유지 · B31 정식 / B32 시점
- −20° 뒤쪽만 넘어진 이유 H1 (뒤 받아 내기) · H2 (균형각) · H3 (모터 방향 차), 가설 · i_max 제거 실험 · Kv 탐색 · τ_m · 상보 필터 τ (모터 OFF 임시값) 재측정
- 미뤄 둔 것: `sweep_log` 7.6 ms · `b26-c1` LOW 1.46 ms · 전체 pytest 2 분 초과 · IMU θ_g 대조 · G2 · `theta_ref_compare.py` 흘러감 · 오프라인 v̂
- 규칙 후보: 이전 30 건 + 이 세션 2 건 (질문으로 시작해도 계획 보고 · 모델 계산의 가정 명시)
