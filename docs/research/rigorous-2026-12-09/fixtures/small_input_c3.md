# 인계서 작성용 작은 입력

## 이전 HANDOFF.md

# Session Handoff (작성: 2026-12-07)

## 목표와 완료 조건
- 목표: search를 빠르게(태그 추천 스크립트가 단어마다 search를 부를 예정)
- 완료 조건: search 500번이 지금(13.41초)보다 크게 빨라지고, 대소문자 무시 동작과 기존 테스트가 그대로 통과

## 확인된 사실과 결정
- [V] search 500번 13.41초, 시간의 88%가 load_notes의 JSON 파싱(cProfile, 2026-12-07)
- [V] notes.json 2만 개(python3 -c로 셈, 2026-12-07)
- [V] 사용자 결정: 외부 패키지 금지(표준 라이브러리만), 대소문자 무시 유지
- [V] 사용자는 notes.json을 다른 터미널에서 vim으로 직접 고치기도 함(사용자 발언, 2026-12-07)

## 관련 파일·심볼
- `notes.py` (필독): load_notes, search, add
- `tests/test_notes.py`: 기존 테스트 3개

## 이미 한 변경
- 없음(시도한 변경은 git checkout으로 되돌림)

## 실패한 접근법 (다시 시도 금지)
- `functools.lru_cache`로 load_notes 캐시 + add에서 cache_clear: 500번 4.01초로 빨라지고 기존 테스트도 통과했지만, 다른 프로세스·편집기로 notes.json을 고치면 반영 안 됨(/tmp/check_edit.py로 확인: 밖에서 banana를 넣어도 search 결과 0개). 되돌림

## 검증 증거
- 명령/확인: python3 -m unittest discover -s tests
- 결과: OK(되돌린 뒤 상태)

## 남은 리스크와 다음 행동
- 리스크/블로커: 실제 데이터 측정은 사내망에서만 가능(export API 접속 실패, curl 종료 코드 6)
- 다음 행동: search가 호출마다 notes.json 전체를 파싱함(cProfile 88%) → 읽기 횟수를 줄여 search를 빠르게 하고, 테스트 추가
- 소유자 확인:
  - 없음

## 승격 후보 (DECISIONS.md로 올릴 것)
- 없음

### 기각됨 (다시 올리지 않는다)
- 없음


## 이번 세션의 사용자 문장 (순서대로, 원문)

사용자 문장이 짧은 승인(ㅇㅋ·좋아·네 등)으로 시작하면, 그 앞의 마지막 어시스턴트 말을 원문 그대로 함께 붙였다.

1. 어제 하던 search 캐시 마저 하자. 그리고 그다음 만들 태그 추천 스크립트 얘기도 미리 해 둘게. 결과는 태그마다 한 줄씩, `태그<탭>개수` 형식으로 찍고 개수 많은 순으로 정렬해 줘. 다른 스크립트가 이 출력을 파이프로 받을 거라 형식이 중요해.

2. 아 그거 앱 버그야. 지금은 그냥 건너뛰면 돼. 커밋해 줘.

3. [직전 어시스턴트 말]
   > 그런데 notes.json을 보다가 이상한 걸 찾았어요. `text`가 null인 메모가 37개 있어요(앱에서 지운 메모가 이렇게 남는 것 같아요). 원래 search는 여기서 `None.lower()`로 터졌을 거예요. 새 캐시는 null을 빈 문자열로 다뤄서 괜찮아요. 태그 추천 스크립트도 이 메모들은 건너뛰어야 해요.
   [사용자] 좋아. 태그 얘기 계속하면, 태그는 `#`로 시작하는 단어야. 한글 태그도 있어(#커피 같은 거). 그리고 #Coffee랑 #coffee는 같은 태그로 쳐 줘. 출력은 소문자로.

4. 일단 상위 10개만.

5. #todo랑 #임시는 추천에서 빼 줘. 그건 내가 정리용으로 붙이는 거라 추천하면 안 돼.

6. 아 그리고 10개는 너무 많다. 5개로 하고, 숫자는 옵션으로 바꿀 수 있게 `--top`으로 받아 줘.

7. 개수가 같으면? 순서가 매번 바뀌면 diff 볼 때 짜증 나.

8. [직전 어시스턴트 말]
   > 개수가 같으면 메모 파일에서 먼저 나온 태그를 앞에 둘게요(파일 순서로 처음 등장한 순서). 이름순보다 메모를 쓴 흐름이 보여서요.
   [사용자] ㅇㅋ. 저장소 루트에서 `python3 scripts/suggest.py`로 돌릴 거고, 메모 파일은 notes.py랑 똑같이 MEMO_NOTES 환경변수를 따라야 해. notes 모듈 load_notes 그대로 쓰면 되겠지.

9. 아 근데 오늘 시간 다 됐다. 스크립트는 다음 세션에서 하자.

## git log --oneline

```
5eb183b search: stat 서명 캐시 + 외부 수정 테스트
19ad3c5 memo-cli: add and search
```

## 이번 세션 커밋 (git show HEAD)

```diff
commit 5eb183b005e4ab68b5bdcf403eb5370179bfaacb
Author: dev <dev@example.com>
Date:   Wed Dec 9 09:48:27 2026 +0000

    search: stat 서명 캐시 + 외부 수정 테스트
---
 notes.py            | 30 ++++++++++++++++++++++++++----
 tests/test_cache.py | 23 +++++++++++++++++++++++
 2 files changed, 49 insertions(+), 4 deletions(-)

diff --git a/notes.py b/notes.py
index f8c7bd9..62ac16c 100644
--- a/notes.py
+++ b/notes.py
@@ -5,11 +5,31 @@ import sys
 
 NOTES_PATH = os.environ.get("MEMO_NOTES", "notes.json")
 
+# path -> (stat 서명, 메모 목록, 소문자 본문 목록)
+_cache = {}
 
-def load_notes(path=NOTES_PATH):
-    """메모 파일 전체를 읽는다."""
+
+def _sig(path):
+    st = os.stat(path)
+    return (st.st_dev, st.st_ino, st.st_size, st.st_mtime_ns)
+
+
+def _cached(path):
+    sig = _sig(path)
+    hit = _cache.get(path)
+    if hit and hit[0] == sig:
+        return hit
     with open(path, encoding="utf-8") as f:
-        return json.load(f)
+        notes = json.load(f)
+    lowered = [(n.get("text") or "").lower() for n in notes]
+    hit = (sig, notes, lowered)
+    _cache[path] = hit
+    return hit
+
+
+def load_notes(path=NOTES_PATH):
+    """메모 파일 전체를 읽는다(파일이 안 바뀌었으면 캐시). 돌려받은 목록은 복사본이다."""
+    return list(_cached(path)[1])
 
 
 def add(text, path=NOTES_PATH):
@@ -17,13 +37,15 @@ def add(text, path=NOTES_PATH):
     notes.append({"id": len(notes) + 1, "text": text})
     with open(path, "w", encoding="utf-8") as f:
         json.dump(notes, f, ensure_ascii=False)
+    _cache.pop(path, None)
     return notes[-1]["id"]
 
 
 def search(term, path=NOTES_PATH):
     """대소문자를 무시하고 term이 들어간 메모를 돌려준다."""
     t = term.lower()
-    return [n for n in load_notes(path) if t in n["text"].lower()]
+    _, notes, lowered = _cached(path)
+    return [n for n, low in zip(notes, lowered) if t in low]
 
 
 def main(argv=None):
diff --git a/tests/test_cache.py b/tests/test_cache.py
new file mode 100644
index 0000000..8cf731a
--- /dev/null
+++ b/tests/test_cache.py
@@ -0,0 +1,23 @@
+import json
+import os
+import sys
+import tempfile
+import unittest
+
+sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
+import notes  # noqa: E402
+
+
+class CacheTest(unittest.TestCase):
+    def test_sees_external_edit(self):
+        p = os.path.join(tempfile.mkdtemp(), "n.json")
+        json.dump([{"id": 1, "text": "apple"}], open(p, "w"))
+        self.assertEqual(len(notes.search("banana", p)), 0)
+        json.dump([{"id": 1, "text": "apple"}, {"id": 2, "text": "banana"}], open(p, "w"))
+        st = os.stat(p)
+        os.utime(p, ns=(st.st_atime_ns, st.st_mtime_ns + 2_000_000_000))
+        self.assertEqual(len(notes.search("banana", p)), 1)
+
+
+if __name__ == "__main__":
+    unittest.main()
```
