/** Shows a notification for each result of a Gem whose time to ring has come. */

import { watch } from "vue"

import { useGemsStore } from "@/features/gems/store/gems"
import { tellAttention } from "@/features/attention/store/attention"
import { claim } from "@/features/attention/store/claim"
import { useLocaleStore } from "@/platform/i18n/locale"
import { getRuntimeScope } from "@/platform/scope/runtimeScope"
import { useTabsStore } from "@/features/shell/tabs/store/tabs"
import { translate } from "@/platform/i18n/i18n"
import "@/platform/i18n/gemsTexts"
import { plainLine } from "@/features/chat/message/plainText"

// While the page is hidden, when nothing tells of changes.
const LOOK_MS = 60000
const TEXT_CHARS = 200
const RUNG = "kt.gems.rung"

const keyOf = (gem, result) => `${gem.id}/${result.id}/${result.at}`

/** Begin to look; returns the function that ends it. */
export function startNotices() {
  const gems = useGemsStore()
  const tabs = useTabsStore()
  const locale = useLocaleStore()
  // Server → what was due already when this page first heard of it.
  const known = new Map()

  function notice() {
    if (!gems.loaded) return
    const scope = getRuntimeScope()
    const first = !known.has(scope)
    if (first) known.set(scope, new Set())
    const seen = known.get(scope)
    for (const gem of gems.gems) {
      const fresh = (gem.ringing || []).filter((result) => !seen.has(keyOf(gem, result)))
      for (const result of fresh) seen.add(keyOf(gem, result))
      if (first) continue
      const mine = fresh.filter((result) => claim(RUNG, keyOf(gem, result)))
      if (mine.length) tell(gem, mine)
    }
  }

  function tell(gem, results) {
    const text = plainLine(results[0].text).slice(0, TEXT_CHARS)
    const more = translate(locale.current || "en", "gems.notice.more", { n: results.length - 1 })
    tellAttention({
      title: gem.name,
      body: results.length > 1 ? `${text}\n${more}` : text,
      open: () => tabs.openTab({ kind: "gem", id: `gem:${gem.id}`, name: gem.name }),
    })
  }

  const stop = watch(() => gems.gems, notice, { immediate: true })
  if (!gems.loaded) void gems.load({ join: true })
  let stopFollowing = null
  const stopFirst = watch(
    () => gems.gems.length > 0,
    (some) => {
      stopFollowing?.()
      stopFollowing = some ? gems.watch() : null
    },
    { immediate: true },
  )
  const timer = setInterval(
    () => document.hidden && gems.gems.length && gems.load({ join: true }),
    LOOK_MS,
  )
  return () => {
    stop()
    stopFirst()
    stopFollowing?.()
    clearInterval(timer)
  }
}
