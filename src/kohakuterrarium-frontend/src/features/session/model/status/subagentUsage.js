/** What the sub-agents of a session used and cost, of the whole session and not only since this page saw it. */

import { onScopeDispose, watch } from "vue"

import { sessionAPI } from "@/platform/api/api"
import { costIn, madeMedia } from "@/platform/cost/cost"

/** A busy sub-agent does not ask each time. */
const REST_MS = 3000

/** Chat store -> its last question `{name, generation, at}`: who asks beside it shares the answer. */
const asked = new WeakMap()

function fromServer(totals) {
  const used = totals?.subagents
  if (!used) return null
  const [prompt, completion, cached] = ["prompt", "completion", "cached"].map(
    (name) => used.tokens?.[name] || 0,
  )
  const total = prompt + completion
  return { prompt, completion, cached, total, cost: costIn(used, total) }
}

async function ask(chat, name) {
  const generation = chat._instanceGeneration
  const last = asked.get(chat)
  const same = last?.name === name && last.generation === generation
  if (!name || (same && Date.now() - last.at < REST_MS)) return
  const question = { name, generation, at: Date.now() }
  asked.set(chat, question)
  try {
    const { totals } = await sessionAPI.getSubagentUsage(name)
    if (asked.get(chat) === question && chat._instanceGeneration === generation)
      chat.savedSubagentUsage = fromServer(totals)
  } catch {
    // The jobs seen here stand in until the next time.
  }
}

/**
 * Keep `chat.subagentUsage` that of the whole session while the caller shows
 * it: asked at the start and after sub-agents used more. `name()` is what the
 * session is saved under; nothing is asked while `wanted()` is false.
 */
export function keepSubagentUsage(chat, name, wanted = () => true) {
  let timer = null
  const now = () => wanted() && ask(chat, name())
  watch([name, wanted, () => chat._instanceGeneration], now, { immediate: true })
  watch(
    () =>
      Object.values(chat.subagentUsageByJob || {}).reduce(
        (n, job) => n + (job.total || 0) + madeMedia(job.cost),
        0,
      ),
    () => {
      clearTimeout(timer)
      timer = setTimeout(now, REST_MS)
    },
  )
  onScopeDispose(() => clearTimeout(timer))
}
