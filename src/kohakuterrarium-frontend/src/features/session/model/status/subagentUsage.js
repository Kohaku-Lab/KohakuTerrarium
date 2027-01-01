/**
 * What the sub-agents of a session and the creatures that left it used and cost, of the
 * whole session and not only since this page saw it.
 */

import { onScopeDispose, watch } from "vue"

import { sessionAPI } from "@/platform/api/api"
import { costIn, madeMedia, sumUsage, usageWithout } from "@/platform/cost/cost"

/** A busy sub-agent does not ask each time. */
const REST_MS = 3000

/** Chat store -> its last question `{name, generation, at}`: who asks beside it shares the answer. */
const asked = new WeakMap()

function fromServer(used) {
  if (!used) return null
  const [prompt, completion, cached] = ["prompt", "completion", "cached"].map(
    (name) => used.tokens?.[name] || 0,
  )
  const total = prompt + completion
  return { prompt, completion, cached, total, cost: costIn(used, total) }
}

// The jobs of side conversations are named `<conversation>:<question>`, all others have no colon.
const SIDE_JOB = /^[^:]*:[^:]+:\d+$/

/** `{sides, others}`: what side conversations (/btw) used of `chat.subagentUsage`, and what the rest of it did. */
export function splitSubagentUsage(chat) {
  const whole = chat.subagentUsage || sumUsage([])
  const jobs = Object.entries(chat.subagentUsageByJob || {})
  const seen = sumUsage(jobs.filter(([key]) => SIDE_JOB.test(key)).map(([, used]) => used))
  const saved = chat.savedSubagentUsage?.sides
  const sides = saved && saved.total >= seen.total ? saved : seen
  return { sides, others: usageWithout(whole, sides) }
}

/**
 * The creatures that left, each with what it used, `shown`, the name to read, numbered when
 * several had it, and the machine `node` of one that was removed there.
 */
function leftFrom(creatures) {
  const times = new Map()
  return creatures.map((one) => {
    const own = one.shown || one.name
    const time = (times.get(own) || 0) + 1
    times.set(own, time)
    const shown = time > 1 ? `${own} (${time})` : own
    return { name: one.name, shown, node: one.node_id || "", ...fromServer(one) }
  })
}

async function ask(chat, name) {
  const generation = chat._instanceGeneration
  const last = asked.get(chat)
  const same = last?.name === name && last.generation === generation
  if (!name || (same && Date.now() - last.at < REST_MS)) return
  const question = { name, generation, at: Date.now() }
  asked.set(chat, question)
  try {
    const { totals, left = [] } = await sessionAPI.getSubagentUsage(name)
    if (asked.get(chat) !== question || chat._instanceGeneration !== generation) return
    const saved = fromServer(totals?.subagents)
    chat.savedSubagentUsage = saved && { ...saved, sides: fromServer(totals.side_conversations) }
    chat.leftUsage = leftFrom(left)
  } catch {
    // The jobs seen here stand in until the next time.
  }
}

/**
 * Keep `chat.subagentUsage` and `chat.leftUsage` those of the whole session while the
 * caller shows them: asked at the start, after sub-agents used more and after a creature
 * left or came. `name()` is what the session is saved under; nothing is asked while
 * `wanted()` is false.
 */
export function keepSubagentUsage(chat, name, wanted = () => true) {
  let timer = null
  const now = () => wanted() && ask(chat, name())
  watch([name, wanted, () => chat._instanceGeneration], now, { immediate: true })
  const later = () => {
    clearTimeout(timer)
    timer = setTimeout(now, REST_MS)
  }
  watch(() => (chat.tabsLeft || []).join("\n"), later)
  watch(
    () =>
      Object.values(chat.subagentUsageByJob || {}).reduce(
        (n, job) => n + (job.total || 0) + madeMedia(job.cost),
        0,
      ),
    later,
  )
  onScopeDispose(() => clearTimeout(timer))
}
