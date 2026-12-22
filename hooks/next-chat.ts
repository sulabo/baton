// 한 번 눌러 새 대화로 이어 가기 — 묻고, 인계서를 갱신시키고, /clear하고, "이어서"를 보낸다.
// 물을지·비워도 되는지는 lib/next_chat.py가 정한다(까닭과 상태는 그 파일). 여기서는 사용자가 고르기 전이나 판정이 ok가 아닐 때 절대 비우지 않는다.
// 터미널에서만 돈다 — 데스크톱·VS Code에서는 안 돌려 봤다. 모듈을 모르는 Claude Code와 Codex에서는 예전처럼 안내 한 줄만 나온다.
import type { EngineInterface, Register } from 'claude-code'

type Texts = Record<'question' | 'header' | 'yes' | 'no' | 'prompt' | 'resume' | 'kept' | 'failed' | 'lost', string>

let isTerminal = false
let saving: Texts | undefined // 인계서를 갱신하는 턴이 도는 동안만 값이 있다
let moving: { t: Texts; isCancelled: boolean } | undefined // 판정을 읽고 /clear하는 동안. 그사이 새 요청이 오면 취소로 바뀐다

async function ask<T>($: EngineInterface, ...args: string[]): Promise<T | undefined> {
  const { exitCode, stdout } = await $.process.run(['python3', `${$.plugin.root}/lib/next_chat.py`, ...args], { timeoutMs: 10_000 })
  return exitCode === 0 && stdout.trim() ? (JSON.parse(stdout) as T) : undefined
}

async function kept($: EngineInterface) {
  await ask($, 'log', await $.session.id(), 'kept').catch(() => undefined)
}

async function hasDraft($: EngineInterface) {
  return (await $.prompt.read()).text.trim() !== ''
}

async function offer($: EngineInterface) {
  if (await hasDraft($)) return // 글을 쓰는 중에 창을 띄우지 않는다. 다음 턴 끝에 다시 본다
  const id = await $.session.id()
  const t = await ask<Texts>($, 'take', id)
  if (!t) return
  let answer = ''
  try {
    answer = await $.ui.ask(t.question, { options: [t.yes, t.no], header: t.header })
  } catch {
    // Esc로 닫음 — 안 함과 같다
  }
  await ask($, 'log', id, answer === t.yes ? 'yes' : 'no')
  if (answer !== t.yes) return
  try {
    const sent = await $.prompt.submit({ text: t.prompt, asUser: true }) // 그 턴이 시작할 때 돌아온다
    if (sent.drop !== undefined) throw new Error(sent.drop)
    saving = t
  } catch {
    $.ui.log(t.failed)
  }
}

async function move($: EngineInterface, now: NonNullable<typeof moving>) {
  const { t } = now
  const id = await $.session.id()
  let isMoved = false
  try {
    const verdict = await ask<{ ok: boolean; why?: string }>($, 'ready', id)
    if (verdict?.ok !== true) {
      $.ui.log(verdict?.why ?? t.failed)
      return
    }
    if (now.isCancelled || (await hasDraft($))) {
      $.ui.log(t.kept)
      return
    }
    await $.command.run({ command: 'clear' })
    isMoved = (await $.session.id()) !== id
    if (!isMoved) return // 아래 clear 훅이 막았다(까닭도 그 훅이 보인다)
    const sent = await $.prompt.submit({ text: t.resume, asUser: true })
    if (sent.drop !== undefined) throw new Error(sent.drop)
  } catch {
    $.ui.log(isMoved ? t.lost : t.failed)
  } finally {
    moving = undefined
    await ask($, 'log', id, isMoved ? 'moved' : 'kept')
  }
}

export const register: Register = on => {
  on('session.start', ($, e, next) => {
    isTerminal = e.isInteractive && e.surface === 'terminal'
    return next(e)
  })
  // 저장하는 동안이나 비우기 직전에 다른 요청이 들어오면 넘어가지 않는다 — 그 요청까지 지우지 않게
  on('prompt.submit', ($, e, next) => {
    if (!(e.origin.kind === 'plugin' && e.origin.name === $.plugin.name)) {
      if (saving) {
        $.ui.log(saving.kept)
        void kept($)
      }
      saving = undefined
      if (moving) moving.isCancelled = true
    }
    return next(e)
  })
  on('command.run', { command: 'clear' }, ($, e, next) => {
    if (e.origin.kind === 'plugin' && e.origin.name === $.plugin.name && moving?.isCancelled) return { text: moving.t.kept }
    return next(e)
  })
  on('session.end', ($, e, next) => {
    saving = undefined // 사용자가 저장 중에 직접 /clear했다 — 새 대화를 또 비우지 않게
    return next(e)
  })
  on('turn.complete', async ($, e, next) => {
    const done = await next(e)
    if (!isTerminal || e.agentId !== undefined) return done
    const t = saving
    saving = undefined
    if (t && e.reason !== 'answer') {
      void kept($) // 사용자가 멈췄다
      return done
    }
    const now = t && (moving = { t, isCancelled: false })
    // $.command.run은 훅이 기다리는 동안 거절된다 — 훅을 끝내고 부른다
    $.clock.after(50, () => void (now ? move($, now) : offer($)).catch(() => undefined))
    return done
  })
}
