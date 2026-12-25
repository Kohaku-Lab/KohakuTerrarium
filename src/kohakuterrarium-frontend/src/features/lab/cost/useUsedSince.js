import { computed, onActivated, onMounted, ref } from "vue"

import { STAMP_MS, lastVisit } from "@/features/lab/cost/lastVisit"
import { formatTokens } from "@/platform/cost/usage"
import { statsAPI } from "@/platform/api/api"
import { costIn, madeMedia } from "@/platform/cost/cost"
import { useCostWords } from "@/platform/cost/costWords"
import { useI18n } from "@/platform/i18n/i18n"
import { afterFirstList } from "@/platform/pageVersion/firstList"
import { CLOCK, dateText } from "@/platform/time/dateText"
import { useVisibilityInterval } from "@/platform/time/useVisibilityInterval"

const DAY = 86400000
// The numbers are read again this often while the page is looked at.
const READ_MS = 5 * 60000
// What a line has room for beside the amount.
const NAMED = ["pictures", "videos", "unpriced", "unpricedMedia"]

/** `at` the way one says it: "today" for all of it, the time today, "yesterday", the day of this week, a date. */
export function sinceWords(at, locale, now = Date.now()) {
  const midnight = (ms) => new Date(ms).setHours(0, 0, 0, 0)
  const days = Math.round((midnight(now) - midnight(at)) / DAY)
  if (days === 1 || at === midnight(now))
    return new Intl.RelativeTimeFormat(locale, { numeric: "auto" }).format(-days, "day")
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
    await afterFirstList()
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
    const parts = [t("lab.cost.tokens", { n: formatTokens(record.tokens) }), main.text]
    if ((cost.covered_tokens || cost.covered_media) && main.kind !== "subscription")
      parts.push(t("lab.cost.andPlan"))
    parts.push(...notes.filter(({ kind }) => NAMED.includes(kind)).map(({ text }) => text))
    return parts.join(" · ")
  }

  const line = computed(() => {
    if (!used.value?.tokens && !madeMedia(used.value)) return ""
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
