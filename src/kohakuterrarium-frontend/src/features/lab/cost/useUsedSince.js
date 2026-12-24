import { computed, onActivated, onMounted, ref } from "vue"

import { STAMP_MS, lastVisit } from "@/features/lab/cost/lastVisit"
import { statsAPI } from "@/platform/api/api"
import { costIn } from "@/platform/cost/cost"
import { shortCount, useCostWords } from "@/platform/cost/costWords"
import { useI18n } from "@/platform/i18n/i18n"
import { CLOCK, dateText } from "@/platform/time/dateText"
import { useVisibilityInterval } from "@/platform/time/useVisibilityInterval"

const DAY = 86400000
// The numbers are read again this often while the page is looked at.
const READ_MS = 5 * 60000

/** `at` the way one says it: the time today, "yesterday", the day of this week, a date. */
export function sinceWords(at, locale, now = Date.now()) {
  const midnight = (ms) => new Date(ms).setHours(0, 0, 0, 0)
  const days = Math.round((midnight(now) - midnight(at)) / DAY)
  if (days === 1) return new Intl.RelativeTimeFormat(locale, { numeric: "auto" }).format(-1, "day")
  if (!days) return dateText(new Date(at), CLOCK, locale)
  const shown = days < 7 ? { weekday: "long" } : { month: "long", day: "numeric" }
  return dateText(new Date(at), shown, locale)
}

/**
 * What the sessions used since the visit before this one: `line` for one line, "" while
 * nothing was used, `sessions` each with its `said`, and how many were `unread`.
 */
export function useUsedSince() {
  const { t, locale } = useI18n()
  const words = useCostWords()
  const used = ref(null)
  let readAt = 0

  async function look() {
    const since = lastVisit()
    if (Date.now() - readAt < READ_MS) return
    readAt = Date.now()
    try {
      used.value = await statsAPI.usage(new Date(since).toISOString())
    } catch {
      readAt = 0
    }
  }

  /** Tokens and what they cost. A subscription is named without an amount: nothing is billed. */
  function said(record) {
    const cost = costIn(record, record.tokens)
    const { main, notes } = words(cost, 2)
    const parts = [t("lab.cost.tokens", { n: shortCount(record.tokens) }), main.text]
    if (cost.covered_tokens && main.kind !== "subscription") parts.push(t("lab.cost.andPlan"))
    parts.push(...notes.filter(({ kind }) => kind === "unpriced").map(({ text }) => text))
    return parts.join(" · ")
  }

  const line = computed(() => {
    if (!used.value?.tokens) return ""
    const when = sinceWords(Date.parse(used.value.since), locale.value)
    return t("lab.cost.since", { when, used: said(used.value) })
  })
  const sessions = computed(() =>
    (used.value?.sessions || []).map((one) => ({ ...one, said: said(one) })),
  )
  const unread = computed(() => used.value?.unread || 0)

  onMounted(look)
  onActivated(look)
  useVisibilityInterval(look, STAMP_MS)
  return { line, sessions, unread }
}
