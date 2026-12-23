// hooks/next-chat.ts — 고르기 전·판정이 ok가 아닐 때·새 요청이 왔을 때 /clear를 부르지 않는가. `claude plugin test .`로 돈다.
import { expect, mock, test } from 'claude-code/testing'
import type { TestBody } from 'claude-code/testing'
import type { On } from 'claude-code'

const T = {
  question: '물음?', header: '새 대화', yes: '예', no: '아니요', prompt: '저장', resume: '이어서',
  kept: '남김', failed: '실패', lost: '끊김',
}

// during: 그 일이 도는 도중에 끼어드는 것(사용자의 새 요청, 대화 옮기기)
type World = {
  answer?: string; isFilled?: boolean; draft?: string; ready?: object | null; offered?: boolean; begun?: boolean
  during?: Partial<Record<'ask' | 'begin' | 'ready' | 'read' | 'submit', () => Promise<unknown>>>
}

function world(on: On, w: World) {
  const clock = mock.clock(on)
  const did: string[] = []
  let id = 's1'
  const once = async (k: 'ask' | 'begin' | 'ready' | 'read' | 'submit') => {
    const f = w.during?.[k]
    if (f) { delete w.during![k]; await f() }
  }
  on('session.start', (_, e) => ({ cwd: e.cwd }))
  on('session.id', () => ({ value: id }))
  on('session.end', (_, e) => ({ sessionId: e.sessionId }))
  on('turn.complete', (_, e) => ({ text: e.answer }))
  on('prompt.read', async () => {
    await once('read')
    return { value: { text: w.draft ?? '', cursor: 0 } }
  })
  on('turn.start', (_, e) => ({ turnId: e.turnId }))
  on('ui.log', (_, e) => { did.push(`log ${e.text}`); return { value: undefined } })
  on('process.run', async (_, e) => {
    const [, , cmd, , action] = e.argv
    if (cmd === 'log') did.push(`action ${action}`)
    if (cmd === 'begin' || cmd === 'ready') await once(cmd)
    const out = cmd === 'take' && w.offered !== false ? T : cmd === 'begin' && w.begun !== false ? { ok: true } : cmd === 'ready' ? w.ready : undefined
    return { value: { exitCode: 0, stdout: out ? JSON.stringify(out) : '', stderr: '', isStdoutTruncated: false, isStderrTruncated: false } }
  })
  on('tool.call', { tool: 'AskUserQuestion' }, async (_, e) => {
    did.push('asked')
    await once('ask')
    if (w.answer === undefined) return { deny: 'dismissed' }
    return { result: { questions: e.questions, answers: { [T.question]: w.answer } } } as never
  })
  on('prompt.submit', async (_, e) => { did.push(`prompt ${e.text}`); await once('submit'); return { text: e.text } })
  on('prompt.fill', (_, e) => { did.push(`fill ${e.text}`); return { isFilled: w.isFilled ?? true } as never })
  on('command.run', async (_, e) => {
    did.push(`/${e.command}`)
    id = 's2'
    return { text: '' }
  })
  return { clock, did }
}

const START = { cwd: '/', surface: 'terminal', isInteractive: true } as const
const end = (turnId: string, reason: 'answer' | 'aborted' | 'error' = 'answer', agentId?: string) =>
  ({ answer: '', durationMs: 1, isAborted: reason === 'aborted', turnId, reason, ...(agentId ? { agentId } : {}) }) as const
const typed = (text: string) => ({ text, origin: { kind: 'composer' }, wait: false }) as never
const OK = { ok: true }

type Kit = Parameters<TestBody>[0]
type W = ReturnType<typeof world>

// 물음이 뜨는 턴
async function first($: Kit, { clock }: W) {
  await $.session.start(START)
  await $.turn.complete(end('t1'))
  await clock.advance(60)
}
// 저장하는 턴
async function save($: Kit, { clock }: W, reason: 'answer' | 'aborted' | 'error' = 'answer') {
  await $.turn.start({ text: T.prompt, turnId: 't2' })
  await $.turn.complete(end('t2', reason))
  await clock.advance(60)
}

test('고르면 저장하고, 판정이 ok면 비우고 이어 간다', async ($, on) => {
  const k = world(on, { answer: T.yes, ready: OK })
  await first($, k)
  expect(k.did).toEqual(['asked', 'prompt 저장'])
  await save($, k)
  expect(k.did.slice(2)).toEqual(['/clear', 'action moved', 'prompt 이어서'])
})

for (const [name, answer] of [['안 함', T.no], ['Esc', undefined]] as const) {
  test(`${name}이면 아무것도 하지 않는다`, async ($, on) => {
    const k = world(on, { answer, ready: OK })
    await first($, k)
    expect(k.did).toEqual(['asked', 'action no'])
  })
}

test('선택지 대신 직접 쓴 글은 입력칸에 남긴다', async ($, on) => {
  const k = world(on, { answer: '이것부터 해 줘', ready: OK })
  await first($, k)
  expect(k.did).toEqual(['asked', 'fill 이것부터 해 줘', 'action no'])
})

test('입력칸에 못 옮긴 글은 화면에 보인다', async ($, on) => {
  const k = world(on, { answer: '이것부터 해 줘', isFilled: false })
  await first($, k)
  expect(k.did).toEqual(['asked', 'fill 이것부터 해 줘', 'log 이것부터 해 줘', 'action no'])
})

test('멈추거나 오류로 끝난 턴 뒤에는 묻지 않고 다음 턴 끝에 묻는다', async ($, on) => {
  const k = world(on, { answer: T.no })
  await $.session.start(START)
  for (const reason of ['aborted', 'error'] as const) {
    await $.turn.complete(end('t1', reason))
    await k.clock.advance(60)
  }
  expect(k.did).toEqual([])
  await first($, k)
  expect(k.did).toEqual(['asked', 'action no'])
})

test('다음 턴이 벌써 돌면 묻지 않고 그 턴 끝에 묻는다', async ($, on) => {
  const k = world(on, { answer: T.no })
  await $.session.start(START)
  await $.turn.complete(end('t1'))
  await $.turn.start({ text: '다음 일', turnId: 't2' })
  await $.turn.start({ text: '맡긴 일', turnId: 'a', agentId: 'a1' })
  await $.turn.complete(end('a', 'answer', 'a1'))
  await k.clock.advance(60)
  expect(k.did).toEqual([])
  await $.turn.complete(end('t2'))
  await k.clock.advance(60)
  expect(k.did).toEqual(['asked', 'action no'])
})

test('질문이 떠 있는 동안 다른 턴이 돌았으면 예라고 해도 비우지 않는다', async ($, on) => {
  const w: World = { answer: T.yes, ready: OK }
  const k = world(on, w)
  w.during = { ask: () => $.turn.start({ text: '다음 일', turnId: 't2' }) }
  await first($, k)
  expect(k.did).toEqual(['asked', 'log 남김', 'action kept'])
})

for (const [name, reason, ready, log] of [
  ['저장을 멈추면', 'aborted', OK, undefined],
  ['저장이 오류로 끝나면', 'error', OK, 'log 실패'],
  ['판정이 없으면', 'answer', null, 'log 실패'],
  ['판정이 ok가 아니면', 'answer', { ok: false, why: '까닭' }, 'log 까닭'],
] as const) {
  test(`${name} 비우지 않는다`, async ($, on) => {
    const k = world(on, { answer: T.yes, ready })
    await first($, k)
    await save($, k, reason)
    expect(k.did.slice(2)).toEqual([...(log ? [log] : []), 'action kept'])
  })
}

test('기준을 못 적으면 저장도 맡기지 않는다', async ($, on) => {
  const k = world(on, { answer: T.yes, ready: OK, begun: false })
  await first($, k)
  expect(k.did).toEqual(['asked', 'log 실패', 'action kept'])
})

// 고른 때부터 /clear 직전까지 어느 틈에 새 요청이 와도
for (const at of ['begin', 'submit', 'ready', 'read'] as const) {
  test(`${at} 도중에 온 새 요청을 지우지 않는다`, async ($, on) => {
    const w: World = { answer: T.yes, ready: OK }
    const k = world(on, w)
    const barge = { [at]: () => $.prompt.submit(typed('이것도 해 줘')) }
    if (at === 'begin' || at === 'submit') w.during = barge
    await first($, k)
    if (at === 'ready' || at === 'read') w.during = barge
    await save($, k)
    expect(k.did).toContain('prompt 이것도 해 줘')
    expect(k.did).toContain('log 남김')
    expect(k.did).not.toContain('/clear')
  })
}

test('저장하는 동안 온 새 요청을 지우지 않는다', async ($, on) => {
  const k = world(on, { answer: T.yes, ready: OK })
  await first($, k)
  await $.prompt.submit(typed('이것도 해 줘'))
  await save($, k)
  expect(k.did).toContain('log 남김')
  expect(k.did).not.toContain('/clear')
})

// `!명령`은 다른 턴으로, /compact는 사람이 친 명령으로만 보인다
for (const [name, barge, log] of [
  ['!명령', ($: Kit) => $.turn.start({ text: '<bash-stdout>hi</bash-stdout>', turnId: 't3' }), ['log 남김']],
  ['/compact', ($: Kit) => $.command.run({ command: 'compact', args: '', origin: { kind: 'composer' } } as never), ['log 남김']],
  ['직접 친 /clear', ($: Kit) => $.command.run({ command: 'clear', args: '', origin: { kind: 'composer' } } as never), []],
] as const) {
  test(`저장 뒤에 돈 ${name}의 결과를 지우지 않는다`, async ($, on) => {
    const w: World = { answer: T.yes, ready: OK }
    const k = world(on, w)
    await first($, k)
    w.during = { ready: () => barge($) }
    await save($, k)
    expect(k.did.slice(2).filter(x => !x.startsWith('/'))).toEqual([...log, 'action kept'])
    expect(k.did).not.toContain('prompt 이어서')
  })
}

test('다른 턴이 끝난 것을 저장으로 보지 않는다', async ($, on) => {
  const k = world(on, { answer: T.yes, ready: OK })
  await first($, k)
  await $.turn.complete(end('t9'))
  await k.clock.advance(60)
  expect(k.did).not.toContain('/clear')
  await save($, k)
  expect(k.did).toContain('/clear')
})

test('사용자가 다른 대화로 옮기면 그 대화를 비우지 않는다', async ($, on) => {
  const w: World = { answer: T.yes, ready: OK }
  const k = world(on, w)
  await first($, k)
  w.during = { ready: () => $.session.end({ reason: 'resume', sessionId: 's1', resume: {} } as never) }
  await save($, k)
  expect(k.did.slice(2)).toEqual(['action kept'])
})

test('쓰던 글이 있으면 묻지도 비우지도 않는다', async ($, on) => {
  const w: World = { answer: T.yes, ready: OK, draft: '쓰는 중' }
  const k = world(on, w)
  await first($, k)
  expect(k.did).toEqual([])
  w.draft = ''
  await first($, k)
  w.draft = '쓰는 중'
  await save($, k)
  expect(k.did).toContain('log 남김')
  expect(k.did).not.toContain('/clear')
})

test('서브에이전트의 턴·터미널이 아닌 화면·-p에서는 묻지 않는다', async ($, on) => {
  const { clock, did } = world(on, { answer: T.yes })
  await $.session.start(START)
  await $.turn.complete(end('t1', 'answer', 'a1'))
  await clock.advance(60)
  for (const start of [{ ...START, surface: 'desktop' }, { ...START, surface: null, isInteractive: false }] as const) {
    await $.session.start(start)
    await $.turn.complete(end('t1'))
    await clock.advance(60)
  }
  expect(did).toEqual([])
})
