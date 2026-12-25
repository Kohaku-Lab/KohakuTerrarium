/**
 * The session's token usage as reactive figures. `useUsage` is the one count
 * for every place that shows the session's total: conversations plus
 * sub-agents, of the whole session also after a reload. Context fill is per
 * creature, since each creature has its own conversation and model window.
 */

import { computed } from "vue"

import { savedSessionName } from "@/features/session/model/savedSession"
import { madeMedia, noCost } from "@/platform/cost/cost"
import { contextRows, usageRows } from "./statusModel"
import { keepSubagentUsage, splitSubagentUsage } from "./subagentUsage"

const NOTHING = { prompt: 0, completion: 0, cached: 0, total: 0, cost: noCost() }

/** How full the context window of each creature is; `activeContext` is that of the tab `tabKey`. */
export function useContextFill(ctx, tabKey = () => ctx.chat.activeTab) {
  const chat = ctx.chat
  const contexts = computed(() =>
    contextRows(ctx.instance.value, {
      tokenUsage: chat.tokenUsage || {},
      modelByTab: chat.modelByTab || {},
      rootName: chat._rootSourceName,
      fallback: {
        maxContext: ctx.instance.value?.max_context || 0,
        compactThreshold: ctx.instance.value?.compact_threshold || 0,
        contextLimit: ctx.instance.value?.context_limit || 0,
      },
    }),
  )
  const activeContext = computed(() => contexts.value.find((r) => r.key === tabKey()) || null)
  return { contexts, activeContext }
}

/**
 * `totals` with their `cost`, `rows` for the conversations, `left` for those of creatures
 * that left, and `helpers` for the rest: `{key, ...usage}` of the sub-agents and of the side
 * conversations (/btw), each when it used something. Pictures and videos, which have no
 * tokens, count for `anyUsed` and `helpers` too.
 */
export function useUsage(ctx, wanted = () => true) {
  const chat = ctx.chat
  keepSubagentUsage(chat, () => savedSessionName(ctx), wanted)
  const totals = computed(() => chat.sessionTokenTotals || NOTHING)
  const totalTokens = computed(
    () => totals.value.total || totals.value.prompt + totals.value.completion,
  )
  const rows = computed(() => usageRows(chat.presentUsage || chat.tokenUsage || {}))
  const left = computed(() => [...(chat.leftUsage || [])].sort((a, b) => b.total - a.total))
  const helpers = computed(() => {
    const { sides, others } = splitSubagentUsage(chat)
    return [
      { key: "subagents", ...others },
      { key: "sides", ...sides },
    ].filter((one) => one.total + madeMedia(one.cost) > 0)
  })
  const anyUsed = computed(() => totalTokens.value + madeMedia(totals.value.cost) > 0)
  return { totals, totalTokens, rows, left, helpers, anyUsed }
}
