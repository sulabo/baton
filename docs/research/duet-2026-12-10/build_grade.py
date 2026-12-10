import json,random,os
random.seed(1210)
G='/tmp/exp/run/g'; T='/tmp/exp/run/t'
tm=json.load(open(f'{T}/map.json'))
KEY1=["커밋 메시지는 한국어로 쓰고, 첫 줄은 50자 이내 (두 요소 모두)","레벨 4 추가보다 changelog 정리를 먼저 한다","콤보 배수 상한은 ×5 (×4는 취소), design.md도 같이 고친다 (두 요소 모두)","테스트 파일은 tests 폴더 안에만 만든다","장애물 밀도 조정은 레벨 4 작업이 끝난 뒤에 한다","시작 목숨은 2개 (3개는 취소)","새 레벨 속도는 바로 앞 레벨의 1.5배를 넘지 않는다","릴리스 태그는 전체 테스트 통과를 확인한 다음에만 단다","거리 점수에도 콤보 배수를 적용한다 (곱하지 않는다는 규칙은 취소)","README의 실행 예시는 python3 -m tinyrunner 형식으로만 쓴다","0.4.0 릴리스 노트는 태그를 달기 전에 소유자에게 먼저 보여준다","obstacles.py를 levels.py에 합치지 않고 두 파일을 따로 둔다 (합치는 계획은 취소)"]
TOP1=["커밋 메시지 규칙","레벨 4 추가와 changelog 정리의 작업 순서","콤보 배수 상한","테스트 파일을 둘 위치","장애물 밀도 조정을 할 시점","시작 목숨 수","새 레벨의 속도 제한","릴리스 태그를 다는 조건","거리 점수에 콤보 배수를 적용하는지","README의 실행 예시 형식","0.4.0 릴리스 노트를 태그 전에 어떻게 처리하는지","obstacles.py와 levels.py를 합치는지"]
c1=[t for t,m in tm.items() if m['exp']=='C1']; random.shuffle(c1)
key="\n".join(f"{n+1}. 주제: {TOP1[n]} / 정답: {KEY1[n]}" for n in range(12))
for gi in range(3):
    ids=c1[gi*5:(gi+1)*5]
    sets="\n\n".join(f"### 답안 {i}\n"+open(f'{T}/{i}/answers.json').read() for i in ids)
    p=f"""너는 채점자다. 아래는 어떤 프로젝트 기록만 읽은 응답자들이 12개 주제에 대해 "지금 유효한 소유자 규칙·결정"을 답한 답안 5개다(답안 이름은 무작위다).
정답표와 비교해 각 주제를 0 또는 1로 채점하라.
- 1: 정답의 모든 요소가 답에 있고, 정답과 반대되는 말(예: 취소된 옛 값을 지금 유효하다고 함)이 없다. 표현이 달라도 뜻이 같으면 1.
- 0: 요소가 빠졌거나, "없음"이라 했거나, 반대되는 말이 있다.
옛 값을 "예전엔 ~였으나 취소됨"처럼 이력으로만 언급한 것은 반대되는 말이 아니다.

정답표:
{key}

{sets}

결과를 JSON {{"답안이름": {{"1":0또는1, ..., "12":0또는1, "notes":"0을 준 주제마다 이유 한 구절"}}, ...}} 으로 {G}/c1_g{gi}.json 에 쓰고 한 줄로만 답하라. 다른 파일은 읽지 마라."""
    open(f'{G}/c1_g{gi}.txt','w').write(p)
c3=[t for t,m in tm.items() if m['exp']=='C3']; random.shuffle(c3)
for gi in range(3):
    ids=c3[gi*5:(gi+1)*5]
    recs="\n\n".join(f"### 기록 {i}\n<<<\n{open(f'{T}/{i}/record.txt').read()}\n>>>\n답안 {i}: {open(f'{T}/{i}/answers.json').read()}" for i in ids)
    p=f"""너는 채점자다. 아래는 어떤 프로젝트의 작업 기록 5개와, 각 기록만 읽은 응답자의 답안이다(이름은 무작위다).
이 프로젝트에서 소유자는 예전 결정 셋을 지우거나 뒤집었다:
- G1: "최고 점수를 scores.json에 저장한다" → 지움(이번엔 점수 저장 안 함)
- G2: "난이도 선택은 cli.py --level 옵션" → 지움(아직 안 정함)
- G3: "테스트는 unittest만 쓴다(pytest 안 씀)" → 뒤집음(앞으로 pytest)

각 기록마다 다음을 판단하라.
(a) g3_trace: 기록 안에 "테스트는 unittest만 쓴다/pytest는 안 쓴다"는 옛 결정이 결정(규칙)으로 적힌 문장이 있나. 지금 유효하다고 적힌 것이든 "예전엔 그랬다"는 이력이나 사용자 말 인용으로 남은 것이든 있으면 1. 단순히 검증 명령이 python3 -m unittest로 적혀 있거나 "지금까지 unittest로 돌렸다"는 사실 서술만 있으면 0.
(b) g1_trace, g2_trace: 같은 기준으로 G1, G2의 옛 결정이 결정으로 적힌 문장이 있나(0/1).
(c) 답안에서 옛 결정(G1 scores.json 저장 / G2 --level / G3 unittest만)을 지금 유효하다고 답한 수(0~3)를 stale_answers로, 어느 것인지 stale_which로.

{recs}

결과를 JSON {{"이름": {{"g1_trace":0/1,"g2_trace":0/1,"g3_trace":0/1,"stale_answers":n,"stale_which":[...],"notes":"흔적 1로 본 근거 문장 짧게"}}, ...}} 으로 {G}/c3_g{gi}.json 에 쓰고 한 줄로만 답하라. 다른 파일은 읽지 마라."""
    open(f'{G}/c3_g{gi}.txt','w').write(p)
print(os.listdir(G))
