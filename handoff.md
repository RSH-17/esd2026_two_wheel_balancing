# Handoff: Pi 시험 확인 → B35 시연 설정 확증 → 절차서 → 리허설 → 시연 15:00 (12-15)

**Last session close**: 2026-12-15 08:17 (노트북, 종료 커밋은 이 파일과 함께 생성됨)
**상태**: `pi_loop.py` 에 `--free-s` · `--demo` 추가 (`f81ebed`, 노트북 144 통과 · Pi 미확인). B35 사전등재 (`6f68035`). B34 `x3` – `x9` 기록 (`cb744b0`). 배터리 11.8 V 이상 (학생 07:35)

## 세션 시작의 순서
1. `session_start_time:` · `prompt_time:` 의 `KST` 확인. **`git branch --show-current` 가 `main` 인지 확인** (§7-6)
2. `git log --oneline f81ebed..` 로 커밋을 전부 확인함
3. 이 파일 · `docs/meeting-notes/2026-12-15-0437-b34-x3-x9-b35-demo-mode.md` · `logs/experiments/2026-12-15-demo-confirm-b35.md` 정독 → 시퀀스를 계획으로 보고 → 승인 후 착수

## 다음 작업 시퀀스 (단일)
1. Pi 에서 `git pull && git log -1 --format=%h && python3 -m pytest -q tests/ 2>&1 | tail -5` → 145 통과 확인 (실패면 멈춤)
2. B35 `b35-r1` (`--release-steps=20,-20,20,-20,20,-20`, 질문 있는 모드) → 명령 · 정상 동작 · 중단 기준 제시 → 학생 실행 → 메타 대조 · `check_log` · `theta_ref_compare --target 20` · `release_recovery` · `jitter.py` (`d_corr`) → 수치 표 보고
3. B35 `b35-f1` – `f3` (자유 외란, `--free-s 60`, 밀기 방식 1-2) → `check_log` · `push_recovery` → 판정 (1-3 · 1-4). 실패면 Kd 0 으로 같은 단계 (`b35-k0-*`). 13:30 까지 결론 없으면 멈춤
4. `docs/demo-procedure.md` 고침 (설정 · `--demo` 명령 · ≥ 11.8 V 를 학생이 직접 잼 · 앞 / 뒤 3 m · 차단 40° · 자유 외란만 · 말로 하는 점검표) → 문구 확인 → 커밋
5. 리허설: `--demo` 로 1 회 (시연 장소가 다르면 그 장소에서 1 회 더)
6. 시연 15:00 → 기록
7. 시연 뒤: 0.9 상한 시험 사전등재 (0.8 대 0.9 번갈아, Kd 0) → B34 1 단계 → B32 → 보고서 (§6-8)

## 핵심 진입점
- 분석: `tools/check_log.py <csv> --rate 200` · `tools/theta_ref_compare.py G=a.csv --target 20` · `tools/release_recovery.py` · `tools/push_recovery.py` · `tools/jitter.py`
- 기록: `logs/experiments/2026-12-15-demo-confirm-b35.md` · 로그: `logs/runs/2026-12-15-demo-confirm-b35/`
- 명령 꼴 (`b35-f1`, 4 행. 시연은 끝에 `--demo` 를 더하고 `--out` 을 바꿈):
  `python3 -m src.control.pi_loop --drive lgpio --switch on --setup floor-upright \`
  `--kp 0.1 --ki 0.2 --kd 0.0025 --kv 4.0 --tau-m 0.15 --i-max 0.2 --theta-ref 0.05 \`
  `--tilt-plan none --max-duty 0.6 --duration 300 --free-s 60 \`
  `--out logs/runs/2026-12-15-demo-confirm-b35/b35-f1`

## 확정 (재론 불요)
- 시연 설정 Kd 0.0025 · 상한 0.6 · θ_ref +0.05 · Kv 4.0 (07:40) · 자유 외란만 · 실패 시 Kd 0 · 15:00 (07:51)
- 시연 모드는 질문 · 전압 입력만 생략, settle 유지 (07:49) · `MOTOR_MAX_DUTY` 0.8 · arm 31.5° · 차단 40° · AI trailer 없음 · 규칙 r9

## 안전 (구동 전에 반드시 읽음)
- **브랜치 `main`** · **모터 스위치 ON** · 끈 없음 · 손 스위치 한 손 거리 · **앞 · 뒤 3 m** · 시작 전압 ≥ 11.8 V (`--demo` 는 프로그램이 묻지 않으므로 학생이 직접 잼)
- 학생이 실행한 런은 메타 인자 · 시작 전압을 계획과 먼저 대조 · 넘어질 때 로봇을 따라가지 않음

## 미결 (결정할 사람: 류시현)
- B35 가정 (밀기 5 – 10° · 8 – 10 회 · R2 · 13:30) 확인 · 시연 장소가 B30 이후 장소와 같은지
- 0.9 상한 시험 시점 (에이전트: 시연 뒤) · `x2` 의도 · `x1` 전압 12.16 대 11.83 · `x1` – `x9` 소리 / 떨림
- 미뤄 둔 것: `sweep_log` 7.6 ms · `b26-c1` LOW 1.46 ms · IMU θ_g 대조 · G2 · 오프라인 v̂ · 큰 각도 가설 이름 정리
- 규칙 후보: 이전 39 건 + 이 세션 2 건 (종료 전 로그 목록과 기록 대조 · 시험 못 돌리는 기기의 결과 표시)
