"""훅 스크립트를 바이트코드 캐시로 돌린다: python3 run.py <훅 파일>. 파이썬은 직접 돌린 스크립트를 부를 때마다 다시 컴파일한다 —
handoff-check.py는 그것만 약 20ms이고 Bash·Read·편집 뒤마다 돈다. 캐시 폴더에 못 쓰면 예전처럼 그때그때 컴파일한다."""
import sys

__file__ = sys.argv[1]
del sys.argv[0]
loader = type(__loader__)("__main__", __file__)
try:
    code = loader.get_code("__main__")
except (EOFError, ValueError, TypeError):  # 캐시 파일이 깨졌다 — 그대로 죽으면 저장 검사(비밀값 막기)가 조용히 꺼진다
    code = loader.source_to_code(loader.get_data(__file__), __file__)
exec(code)
