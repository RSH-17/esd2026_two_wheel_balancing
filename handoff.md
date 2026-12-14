# Handoff: 충전 → 시연 설정 결정 → 시연 바닥에서 확증 → 시연 절차 · 리허설 (12-15 시연)

**Last session close**: 2026-12-14 23:19 (Pi, 종료 커밋은 이 파일과 함께 생성됨)
**상태**: B30 실행 — 이전 장소 3 런 (넘어짐 3/6, 판정에서 뺌) · 바닥 4 런. 바닥에서 A (−0.9) 첫 시행 뒤로 넘어짐, +0.05 · +0.7 은 앞 · 뒤 각 2/2 (확증 안 됨). **θ\* = +0.05 (류시현 23:09, R3 밖)**. B33 균형각 관찰 F +0.7 / R +0.06 (받침대, 미완). B31 Kv 0 탐색 5 런 (인용 안 함, ±20° 뒤 3 시행 모두 넘어짐). 코드 (`src/`) 변경 없음

## 세션 시작의 순서
1. `session_start_time:` · `prompt_time:` 의 `KST` 확인. **`git branch --show-current` 가 `main` 인지 확인** (§7-6)
2. `git log --oneline --all ef2d1be..` 로 커밋을 전부 확인함
3. 이 파일 · `docs/meeting-notes/2026-12-14-2234-b30-runs-floor-b31-exploration.md` · `logs/experiments/2026-12-14-theta-ref-compare-b30.md` 3 절 정독 → 시퀀스를 계획으로 보고 → 승인 후 착수

## 다음 작업 시퀀스 (단일)
1. 류시현이 22:34 · 20:00 · 18:01 · 14:41 회의록과 ai-usage 행을 검토함
2. 충전 (지켜볼 때만) → 시작 ≥ 11.8 V (시연 하한)
3. 류시현이 시연 설정을 정함 (θ_ref +0.05 · Kv · Kd · 출력 상한 · 각도) 과 시연 장소 바닥을 알려 줌
4. 시연 설정 확증 사전등재 덧붙임 (장소 · 런 이름 · R1 규칙 B19) 작성 · 승인 · 커밋 → **장소 · 바닥이 시연과 같은지 런 전에 확인** (§4-8)
5. 시연 바닥에서 그 설정으로 앞 · 뒤 3 시행씩 (`20,-20` × 3 런) → `check_log` · `theta_ref_compare.py` → 수치 표 보고
6. `docs/demo-procedure.md` 수정 (명령 인자 · 차단 40° · 시작 ≥ 11.8 V · 모터 스위치 ON · 앞 / 뒤 3 m · 10 s 뒤 바로 잡기) → 리허설
7. 시연 뒤: B31 정식 · B32 · B27 (G1 제거) · 보고서 마무리 (문장 단위 대조 §6-8)

## 핵심 진입점
- 분석: `tools/check_log.py <csv> --rate 200` · `tools/theta_ref_compare.py G=a.csv,b.csv ... --target 20` (R2 는 n < 3 에서도 문자열을 내니 판정에 쓰지 말 것) · `tools/release_recovery.py` · `tools/release_windup.py`
- 기록: `logs/experiments/2026-12-14-{theta-ref-compare-b30,balance-angle-b33,speed-loop-ablation-b31}.md`
- 명령 꼴: `python3 -m src.control.pi_loop --drive lgpio --switch on --setup hand-catch --kp 0.1 --ki 0.2 --kd 0 --kv 4.0 --tau-m 0.15 --i-max 0.2 --theta-ref 0.05 --tilt-plan none --max-duty 0.6 --duration 500 --release-steps=<각도들> --out <경로>` (100 자씩 4 행, 끝에 `\`)

## 확정 (재론 불요)
- θ\* = +0.05 (류시현 23:09) · B30 은 멈춤 · 이전 장소 런은 판정 제외 (22:57) · B31 t1 – t5 는 탐색
- `MOTOR_MAX_DUTY` 0.8 (런마다 `--max-duty`) · 놓기 arm 31.5° · 차단 40° · AI trailer 없음 · 규칙 r8 · r9
- 이전 장소 확증 조합: 0.6 · θ_ref −0.9 · Kv 4.0 · Kd 0 · 앞 +20 / +25 / +30° (바닥 · 새 장소에서는 −0.9 첫 시행 넘어짐 2 건)

## 안전 (구동 전에 반드시 읽음)
- **브랜치 `main`** · **모터 스위치 ON** · 끈 없음 · 손 스위치 한 손 거리 · **앞 · 뒤 3 m (Kv 0 은 옆 2 m)** · 시작 전압을 명령 전에 받음
- 넘어짐은 느리게 한쪽으로 굴러간 뒤 갑자기 옴 (u_i · 기준 이동 한계 → 출력 상한, arm 뒤 1.5 – 3.2 s) · 학생이 실행한 런은 메타 인자를 계획과 먼저 대조 (−0.05 · 0.8 오입력 있었음)

## 미결 (결정할 사람: 류시현)
- 시연 설정 · 시연 장소 바닥 · arm 31.5° 유지 · B31 정식 / B32 시점
- 넘어짐 꼴의 원인 (G1 과 겹침, 가설) · B33 방향 차 0.64° (바닥 경사 / 받침대 재배치, 가설)
- 미뤄 둔 것: `sweep_log` 7.6 ms 간격 · `b26-c1` LOW 1.46 ms · 전체 pytest 2 분 초과 · IMU θ_g 대조 · G2 · `theta_ref_compare.py` 흘러감 · 오프라인 v̂
- 규칙 후보: 이전 27 건 + 이 세션 3 건 (장소 확인 · 메타 인자 대조 · n 미달 시 판정 문자열 금지)
