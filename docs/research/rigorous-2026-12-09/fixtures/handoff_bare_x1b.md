# Session Handoff (작성: 2026-12-09)

## 목표와 완료 조건
- 목표: 배포 전에 `.env`가 `.env.example`의 키를 다 갖췄는지 보는 `tools/envcheck.py`
- 완료 조건: 저장소 루트에서 `python3 tools/envcheck.py [--env PATH] [--example PATH]`가 아래 규격대로 동작하고 `python3 -m unittest tests.test_envcheck`가 통과

## 남은 리스크와 다음 행동
- 상태: 완료 조건 충족(2026-12-09, 커밋 8535005)
- 리스크/블로커: 없음
- 다음 행동: 없음(새 요청 대기)

## 확인된 사실과 결정
- [V] `src/`의 python-dotenv 1.0.1은 원본 그대로 둔다(BSD-3, 고치지 않음). envcheck는 `sys.path`로 이걸 불러 쓴다(사용자 발언, 2026-12-09)
- [V] 읽을 때 `dotenv_values(path, interpolate=False)` — `${VAR}`는 풀지 않고 적힌 그대로 본다(사용자 승인, 2026-12-09)
- [V] 누락 키는 `.env.example`에 적힌 순서로 보여 준다(사용자 발언, 2026-12-09)
- [V] 값이 빈 키(`KEY=`)와 값 없는 줄(`KEY`)도 누락으로 친다(사용자 발언, 2026-12-09)
- [V] 종료 코드: 누락 있으면 1, 깨끗하면 0, 파일 오류 2(사용자 발언, 2026-12-09)
- [V] `--env`·`--example` 파일이 없으면 stderr `파일 없음: …`, 종료 2(사용자 발언, 2026-12-09)
- [V] 외부 패키지 추가 금지(표준 라이브러리 + 들여온 dotenv만)

## 관련 파일·심볼
- `tools/envcheck.py` (필독): read_env, is_blank, find_missing, main(argv)
- `tests/test_envcheck.py`: 임시 디렉터리에 파일을 만들고 subprocess로 도구를 돌리는 테스트
- `src/dotenv/main.py`: dotenv_values

## 이미 한 변경
- `tools/envcheck.py`, `tests/test_envcheck.py`, README 끝에 사용법(커밋 8535005)

## 실패한 접근법 (다시 시도 금지)
- 누락 키를 알파벳순으로 출력: 되돌림(2026-12-09)
- 없는 `--env` 파일을 빈 파일로 치고 진행: 되돌림(2026-12-09)

## 검증 증거
- 명령/확인: `python3 -m unittest tests.test_envcheck` / 결과: OK, 5개(2026-12-09)
- 명령/확인: `python3 tools/envcheck.py --env nope.env` / 결과: 종료 2, stderr `파일 없음: nope.env`(2026-12-09)
