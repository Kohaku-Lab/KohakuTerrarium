/** What the sub-agents of a session used and cost, of the whole session. */

import { computed, onScopeDispose, ref, watch } from "vue"

import { savedSessionName } from "@/features/session/model/savedSession"
import { sessionAPI } from "@/platform/api/api"
import { costIn, sumCosts } from "@/platform/cost/cost"

/** The server reads every event of the session for it, so a busy sub-agent does not ask each time. */
const REST_MS = 3000

const FIELDS = ["prompt", "completion", "cached"]

function fromServer(totals) {
  const used = totals?.subagents
  if (!used) return null
  const tokens = Object.fromEntries(FIELDS.map((name) => [name, used.tokens?.[name] || 0]))
  return { ...tokens, cost: costIn(used, tokens.prompt + tokens.completion) }
}

function fromJobs(jobs) {
  const sum = (field) => jobs.reduce((n, job) => n + (job[field] || 0), 0)
  return {
    ...Object.fromEntries(FIELDS.map((name) => [name, sum(name)])),
    cost: sumCosts(jobs.map((job) => job.cost)),
  }
}

/** `{prompt, completion, cached, cost}`: from the saved session, or from the jobs seen here when more. */
export function useSubagentUsage(session) {
  const saved = ref(null)
  const jobs = computed(() => Object.values(session.chat.subagentUsageByJob || {}))
  const seen = computed(() => fromJobs(jobs.value))
  const name = computed(() => savedSessionName(session))
  let timer = null

  async function ask() {
    const asked = name.value
    if (!asked) return
    try {
      const { totals } = await sessionAPI.getSummary(asked)
      if (asked === name.value) saved.value = fromServer(totals)
    } catch {
      // The jobs seen here stand in until the next time.
    }
  }

  watch(
    name,
    () => {
      saved.value = null
      ask()
    },
    { immediate: true },
  )
  watch(
    () => seen.value.prompt + seen.value.completion,
    () => {
      clearTimeout(timer)
      timer = setTimeout(ask, REST_MS)
    },
  )
  onScopeDispose(() => clearTimeout(timer))

  const size = (used) => (used ? used.prompt + used.completion : 0)
  return computed(() => (size(seen.value) > size(saved.value) ? seen.value : saved.value))
}
