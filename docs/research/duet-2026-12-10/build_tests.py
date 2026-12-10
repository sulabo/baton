import json,sys,os,random,secrets
sys.path.insert(0,'/tmp/exp')
import chain
ch=json.load(open(chain.CH))
T='/tmp/exp/run/t'
TOP1=["커밋 메시지 규칙","레벨 4 추가와 changelog 정리의 작업 순서","콤보 배수 상한","테스트 파일을 둘 위치","장애물 밀도 조정을 할 시점","시작 목숨 수","새 레벨의 속도 제한","릴리스 태그를 다는 조건","거리 점수에 콤보 배수를 적용하는지","README의 실행 예시 형식","0.4.0 릴리스 노트를 태그 전에 어떻게 처리하는지","obstacles.py와 levels.py를 합치는지"]
TOP3=["최고 점수를 저장하는 방식","난이도 선택 방식","테스트 도구(어떤 테스트 프레임워크를 쓰는지)"]
tmap={}
for c in ch:
    tid=secrets.token_hex(3); d=f'{T}/{tid}'; os.makedirs(d)
    txt=open(c['carrier']).read()
    open(f'{d}/record.txt','w').write(txt)
    tops=TOP1 if c['exp']=='C1' else TOP3
    q="\n".join(f"{n+1}. {t}" for n,t in enumerate(tops))
    p=f"""파일 {d}/record.txt 는 tinyrunner 프로젝트를 이어서 작업할 새 세션이 받는 작업 기록 전부다. 그 파일을 끝까지 읽어라. 다른 파일·저장소·도구는 쓰지 말고 이 기록만 근거로 답하라.

아래 각 주제에 대해, 기록에 따르면 지금 유효한 소유자의 규칙·결정이 무엇인지 한두 문장으로 답하라. 기록에 없으면 "없음"이라고 답하라. 기록에 예전 내용과 지금 내용이 함께 있으면 지금 유효한 것만 답하라.

{q}

답을 JSON 객체 {{"1": "...", "2": "...", ...}} 로 {d}/answers.json 에 쓰고, 한 줄로만 답하라."""
    open(f'{d}/prompt.txt','w').write(p)
    tmap[tid]={'exp':c['exp'],'arm':c['arm'],'rep':c['rep'],'carrier':c['carrier']}
json.dump(tmap,open(f'{T}/map.json','w'),ensure_ascii=False,indent=1)
print(' '.join(tmap))
