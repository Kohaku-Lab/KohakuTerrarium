/** Shows a notification for each result of a Gem whose time to ring has come. */

import { watch } from "vue"

import { useGemsStore } from "@/features/gems/store/gems"
import { tellAttention } from "@/features/attention/store/attention"
import { useLocaleStore } from "@/platform/i18n/locale"
import { getRuntimeScope } from "@/platform/scope/runtimeScope"
import { useTabsStore } from "@/features/shell/tabs/store/tabs"
import { translate } from "@/platform/i18n/i18n"
import "@/platform/i18n/gemsTexts"
import { plainLine } from "@/features/chat/message/plainText"

// Also while the page is hidden, when nobody else asks for the list.
const LOOK_MS = 60000
const TEXT_CHARS = 200
const RUNG = "kt.gems.rung"
const KEPT = 50

const keyOf = (gem, result) => `${gem.id}/${result.id}/${result.at}`

function rung() {
  try {
    const keys = JSON.parse(localStorage.getItem(RUNG))
    return Array.isArray(keys) ? keys : []
  } catch {
    return []
  }
}

/** Whether no other window of this browser has shown it; from now on this one has. */
function claim(key) {
  const keys = rung()
  if (keys.includes(key)) return false
  localStorage.setItem(RUNG, JSON.stringify([...keys, key].slice(-KEPT)))
  return true
}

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
      const mine = fresh.filter((result) => claim(keyOf(gem, result)))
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
  if (!gems.loaded) void gems.load()
  const timer = setInterval(() => gems.gems.length && gems.load(), LOOK_MS)
  return () => {
    stop()
    clearInterval(timer)
  }
}
