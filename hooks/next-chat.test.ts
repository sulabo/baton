// hooks/next-chat.ts — 고르기 전·판정이 ok가 아닐 때·새 요청이 왔을 때 /clear를 부르지 않는가. `claude plugin test .`로 돈다.
import { expect, mock, test } from 'claude-code/testing'
import type { On } from 'claude-code'

const T = {
  question: '물음?', header: '새 대화', yes: '예', no: '아니요', prompt: '저장', resume: '이어서',
  kept: '남김', failed: '실패', lost: '끊김',
}

type World = { answer?: string; draft?: string; ready?: object | null; offered?: boolean; onClear?: () => Promise<void> }

function world(on: On, w: World) {
  const clock = mock.clock(on)
  const did: string[] = []
  let id = 's1'
  on('session.start', (_, e) => ({ cwd: e.cwd }))
  on('session.id', () => ({ value: id }))
  on('session.end', (_, e) => ({ sessionId: e.sessionId }))
  on('turn.complete', (_, e) => ({ text: e.answer }))
  on('prompt.read', () => ({ value: { text: w.draft ?? '', cursor: 0 } }))
  on('ui.log', (_, e) => { did.push(`log ${e.text}`); return { value: undefined } })
  on('process.run', (_, e) => {
    const [, , cmd, , action] = e.argv
    if (cmd === 'log') did.push(`action ${action}`)
    const out = cmd === 'take' && w.offered !== false ? T : cmd === 'ready' ? w.ready : undefined
    return { value: { exitCode: 0, stdout: out ? JSON.stringify(out) : '', stderr: '', isStdoutTruncated: false, isStderrTruncated: false } }
  })
  on('tool.call', { tool: 'AskUserQuestion' }, (_, e) => {
    did.push('asked')
    if (w.answer === undefined) return { deny: 'dismissed' }
    return { result: { questions: e.questions, answers: { [T.question]: w.answer } } } as never
  })
  on('prompt.submit', (_, e) => { did.push(`prompt ${e.text}`); return { text: e.text } })
  on('command.run', async (_, e) => {
    did.push(`/${e.command}`)
    id = 's2'
    return { text: '' }
  })
  return { clock, did }
}

const START = { cwd: '/', surface: 'terminal', isInteractive: true } as const
const turn = (reason: 'answer' | 'aborted' = 'answer', agentId?: string) =>
  ({ answer: '', durationMs: 1, isAborted: reason === 'aborted', turnId: 't', reason, ...(agentId ? { agentId } : {}) }) as const

test('고르면 저장하고, 판정이 ok면 비우고 이어 간다', async ($, on) => {
  const { clock, did } = world(on, { answer: T.yes, ready: { ok: true } })
  await $.session.start(START)
  await $.turn.complete(turn())
  await clock.advance(60)
  expect(did).toEqual(['asked', 'action yes', 'prompt 저장'])
  await $.turn.complete(turn())
  await clock.advance(60)
  expect(did.slice(3)).toEqual(['/clear', 'prompt 이어서', 'action moved'])
})

for (const [name, answer] of [['안 함', T.no], ['Esc', undefined], ['직접 쓴 답', '나중에']] as const) {
  test(`${name}이면 아무것도 하지 않는다`, async ($, on) => {
    const { clock, did } = world(on, { answer, ready: { ok: true } })
    await $.session.start(START)
    await $.turn.complete(turn())
    await clock.advance(60)
    expect(did).toEqual(['asked', 'action no'])
  })
}

test('저장이 끊기거나 판정이 없거나 ok가 아니면 비우지 않는다', async ($, on) => {
  const w: World = { answer: T.yes, ready: { ok: true } }
  const { clock, did } = world(on, w)
  await $.session.start(START)
  for (const [reason, ready] of [['aborted', { ok: true }], ['answer', null], ['answer', { ok: false, why: '까닭' }]] as const) {
    w.ready = ready
    w.offered = true
    await $.turn.complete(turn())
    await clock.advance(60)
    w.offered = false
    await $.turn.complete(turn(reason))
    await clock.advance(60)
  }
  expect(did).not.toContain('/clear')
  expect(did.filter(x => x === 'action kept')).toHaveLength(3)
  expect(did).toContain('log 까닭')
  expect(did).toContain('log 실패')
})

test('저장하는 동안 새 요청이 오면 넘어가지 않는다', async ($, on) => {
  const { clock, did } = world(on, { answer: T.yes, ready: { ok: true } })
  await $.session.start(START)
  await $.turn.complete(turn())
  await clock.advance(60)
  await $.prompt.submit({ text: '이것도 해 줘', origin: { kind: 'composer' }, wait: false } as never)
  await $.turn.complete(turn())
  await clock.advance(60)
  expect(did).toContain('log 남김')
  expect(did).toContain('action kept')
  expect(did).not.toContain('/clear')
})

test('비우기 직전에 온 새 요청도 지우지 않는다', async ($, on) => {
  const { clock, did } = world(on, { answer: T.yes, ready: { ok: true } })
  await $.session.start(START)
  await $.turn.complete(turn())
  await clock.advance(60)
  await $.turn.complete(turn())
  await $.prompt.submit({ text: '이것도 해 줘', origin: { kind: 'composer' }, wait: false } as never)
  await clock.advance(60)
  expect(did).toContain('log 남김')
  expect(did).not.toContain('/clear')
})

test('쓰던 글이 있으면 묻지도 비우지도 않는다', async ($, on) => {
  const w: World = { answer: T.yes, ready: { ok: true }, draft: '쓰는 중' }
  const { clock, did } = world(on, w)
  await $.session.start(START)
  await $.turn.complete(turn())
  await clock.advance(60)
  expect(did).toEqual([])
  w.draft = ''
  await $.turn.complete(turn())
  await clock.advance(60)
  w.draft = '쓰는 중'
  await $.turn.complete(turn())
  await clock.advance(60)
  expect(did).toContain('log 남김')
  expect(did).not.toContain('/clear')
})

test('서브에이전트의 턴·터미널이 아닌 화면·-p에서는 묻지 않는다', async ($, on) => {
  const { clock, did } = world(on, { answer: T.yes })
  await $.session.start(START)
  await $.turn.complete(turn('answer', 'a1'))
  await clock.advance(60)
  for (const start of [{ ...START, surface: 'desktop' }, { ...START, surface: null, isInteractive: false }] as const) {
    await $.session.start(start)
    await $.turn.complete(turn())
    await clock.advance(60)
  }
  expect(did).toEqual([])
})
