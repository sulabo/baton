// 한 번 골라 새 대화로 이어 가기 — 묻고, 인계서를 갱신시키고, /clear하고, "이어서"를 보낸다.
// 물을지·비워도 되는지는 lib/next_chat.py가 정한다(까닭과 상태는 그 파일). 여기서는 사용자가 고르지 않았거나, 판정이 ok가 아니거나,
// 고른 뒤 다른 요청이 왔으면 비우지 않는다.
// 터미널에서만 돈다 — 데스크톱·VS Code에서는 안 돌려 봤다. 모듈을 모르는 Claude Code와 Codex에서는 예전처럼 안내 한 줄만 나온다.
import type { EngineInterface, Register } from 'claude-code'

type Texts = Record<'question' | 'header' | 'yes' | 'no' | 'prompt' | 'resume' | 'kept' | 'failed' | 'lost', string>
// "예"를 고른 때부터 /clear까지. 그사이 다른 요청이나 다른 대화로 옮기기가 오면 isCancelled가 된다
type Job = { t: Texts; id: string; turnId?: string; isCancelled: boolean }

let isTerminal = false
let job: Job | undefined
let running: string | undefined // 도는 본선 턴의 id
let started = 0 // 시작한 본선 턴 수

async function run<T>($: EngineInterface, ...args: string[]): Promise<T | undefined> {
  const { exitCode, stdout } = await $.process.run(['python3', `${$.plugin.root}/lib/next_chat.py`, ...args], { timeoutMs: 10_000 })
  return exitCode === 0 && stdout.trim() ? (JSON.parse(stdout) as T) : undefined
}

// 넘어가지 않기로 했다 — 일을 거두고, 까닭이 있으면 보인다
function drop($: EngineInterface, why?: string) {
  if (!job) return
  const { id } = job
  job.isCancelled = true
  job = undefined
  if (why) $.ui.log(why)
  void run($, 'log', id, 'kept').catch(() => undefined)
}

async function hasDraft($: EngineInterface) {
  return (await $.prompt.read()).text.trim() !== ''
}

// "Other"에 직접 쓴 글을 잃지 않게 입력칸에 옮긴다. 못 옮기면 화면에 보인다
async function keep($: EngineInterface, text: string) {
  try {
    if ((await $.prompt.fill({ text, mode: 'append' })).isFilled) return
  } catch {
    // 아래에서 보인다
  }
  $.ui.log(text)
}

async function offer($: EngineInterface) {
  if (job || (await hasDraft($))) return // 글을 쓰는 중에 창을 띄우지 않는다. 다음 턴 끝에 다시 본다
  const id = await $.session.id()
  if (running !== undefined) return // 다음 턴이 벌써 돈다 — 꺼내지 않았으니 그 턴 끝에 다시 본다
  const seen = started
  const t = await run<Texts>($, 'take', id)
  if (!t) return
  let answer = ''
  try {
    answer = await $.ui.ask(t.question, { options: [t.yes, t.no], header: t.header })
  } catch {
    // Esc로 닫음 — 안 함과 같다
  }
  if (answer !== t.yes) {
    if (answer && answer !== t.no) await keep($, answer)
    await run($, 'log', id, 'no')
    return
  }
  if (started !== seen) { // 질문이 떠 있는 동안 다른 턴이 돌았다 — 그 답을 보고 고른 "예"인지 모른다
    $.ui.log(t.kept)
    await run($, 'log', id, 'kept')
    return
  }
  const mine: Job = { t, id, isCancelled: false }
  job = mine // 무엇을 기다리기 전에 세운다 — 이 뒤에 온 요청을 놓치지 않게
  try {
    const begun = await run<{ ok: boolean }>($, 'begin', id)
    if (mine.isCancelled) return
    if (begun?.ok !== true) throw new Error('begin')
    const sent = await $.prompt.submit({ text: t.prompt, asUser: true })
    if (sent.drop !== undefined) throw new Error(sent.drop)
  } catch {
    if (!mine.isCancelled) drop($, t.failed)
  }
}

async function move($: EngineInterface, mine: Job) {
  const { t, id } = mine
  let isMoved = false
  try {
    const verdict = await run<{ ok: boolean; why?: string }>($, 'ready', id)
    const isDrafting = await hasDraft($)
    // 여기부터 /clear까지 기다리는 것이 없어야 한다 — 그사이 온 요청을 지운다.
    // ponytail: /clear를 부탁한 뒤 실제로 돌기 전에 온 요청은 못 막는다(엔진이 자기 플러그인의 command.run 훅을 부르지 않는다, 2.1.355).
    // 대화가 쉬는 때라 거의 바로 돈다. 엔진이 조건부 /clear를 주면 그것으로 바꾼다
    if (mine.isCancelled) return
    if (verdict?.ok !== true) return drop($, verdict?.why ?? t.failed)
    if (isDrafting) return drop($, t.kept)
    job = undefined
    await $.command.run({ command: 'clear' })
    isMoved = (await $.session.id()) !== id
    if (!isMoved) throw new Error('not cleared')
    void run($, 'log', id, 'moved').catch(() => undefined)
    const sent = await $.prompt.submit({ text: t.resume, asUser: true })
    if (sent.drop !== undefined) throw new Error(sent.drop)
  } catch {
    if (mine.isCancelled) return
    if (isMoved) return $.ui.log(t.lost)
    job = mine
    drop($, t.failed)
  }
}

export const register: Register = on => {
  on('session.start', ($, e, next) => {
    isTerminal = e.isInteractive && e.surface === 'terminal'
    return next(e)
  })
  // 이 훅은 우리가 보낸 말에는 불리지 않거나 우리 이름으로 불린다 — 그 밖은 모두 새 요청이다(사람, 작업 알림, 다른 대화)
  on('prompt.submit', ($, e, next) => {
    if (!(e.origin.kind === 'plugin' && e.origin.name === $.plugin.name)) drop($, job?.t.kept)
    return next(e)
  })
  on('session.end', ($, e, next) => {
    drop($) // 사용자가 직접 /clear하거나 다른 대화로 옮겼다 — 옮겨 간 대화를 비우지 않게
    return next(e)
  })
  // `!명령`과 /compact 같은 명령은 prompt.submit을 내지 않는다(2.1.355) — 저장 뒤에 시작한 다른 턴과, 사람이 친 명령으로 알아본다
  on('turn.start', ($, e, next) => {
    if (e.agentId === undefined) {
      running = e.turnId
      started++
    }
    if (job && e.agentId === undefined) {
      if (job.turnId === undefined && e.text === job.t.prompt) job.turnId = e.turnId
      else if (job.turnId !== undefined && job.turnId !== e.turnId) drop($, job.t.kept)
    }
    return next(e)
  })
  on('command.run', ($, e, next) => {
    if (e.origin.kind !== 'plugin') drop($, e.command === 'clear' ? undefined : job?.t.kept) // 직접 비우는 사람에게는 말하지 않는다
    return next(e)
  })
  on('turn.complete', async ($, e, next) => {
    if (running === e.turnId) running = undefined
    const done = await next(e)
    if (!isTerminal || e.agentId !== undefined) return done
    const mine = job
    if (mine && mine.turnId !== e.turnId) return done // 저장하는 턴이 아니다
    if (mine && e.reason !== 'answer') {
      drop($, e.reason === 'aborted' ? undefined : mine.t.failed) // 사용자가 멈춘 것은 알리지 않는다
      return done
    }
    // $.command.run은 훅이 기다리는 동안 거절된다 — 훅을 끝내고 부른다
    if (!mine && e.reason !== 'answer') return done // 멈췄거나 오류로 끝났다 — 다음 정상 턴 끝에 묻는다
    $.clock.after(50, () => void (mine ? move($, mine) : offer($)).catch(() => undefined))
    return done
  })
}
