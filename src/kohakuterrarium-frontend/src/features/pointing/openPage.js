/**
 * Tells the managers of this KT (Gems, outside agents) where the user is in the page, and
 * shows what one of them points at.
 *
 * The socket is open while there is a manager, or while a link asks for its guide. The
 * frames are those of `studio/manage/point/pages.py`; what the user types is not in them.
 */

import { computed, onBeforeUnmount, ref, watch } from "vue"
import { ElMessage } from "element-plus"

import { useGemsStore } from "@/features/gems/store/gems"
import { controlsInView, guide, point, progress } from "@/features/pointing/pointing"
import { wanted } from "@/features/pointing/wanted"
import { activeSection } from "@/features/settings/store/settingsNav"
import { useTabsStore } from "@/features/shell/tabs/store/tabs"
import { useSymbiontsStore } from "@/features/symbionts/store/symbionts"
import { useShellKind } from "@/platform/device/useShellKind"
import { useI18n } from "@/platform/i18n/i18n"
import { useLocaleStore } from "@/platform/i18n/locale"
import { watchRuntimeScope } from "@/platform/scope/runtimeScope"
import { openSocket } from "@/platform/ws/wsUrl"

const PATH = "/ws/page"
const RETRY_MIN_MS = 2000
const RETRY_MAX_MS = 60000
// The rows of the managers load their lists first.
const LOOK_AFTER_MS = 3000

const KINDS = { catalog: "library", "saved-sessions": "history", gem: "gems" }

/** Where the user is: an address behind `/?open=` where there is one. */
function placeOf(tab) {
  if (!tab) return ""
  if (tab.kind === "settings") return `settings/${activeSection.value}`
  if (tab.kind === "attach") return tab.target ? `session/${tab.target}` : "session"
  return KINDS[tab.kind] || tab.kind
}

export function useOpenPage() {
  const { t } = useI18n()
  const { kind } = useShellKind()
  const gems = useGemsStore()
  const symbionts = useSymbiontsStore()
  const tabs = useTabsStore()
  const locale = useLocaleStore()
  const visible = ref(document.visibilityState === "visible")

  let socket = null
  let retry = null
  let retryMs = RETRY_MIN_MS

  const needed = computed(() =>
    Boolean(gems.gems.length || symbionts.symbionts.length || wanted.value),
  )
  const here = computed(() => ({
    type: "here",
    place: placeOf(tabs.activeTab),
    layout: kind.value === "touch" ? "phone" : "computer",
    language: locale.locale,
    visible: visible.value,
  }))

  function send(frame) {
    if (socket?.readyState === 1) socket.send(JSON.stringify(frame))
  }

  const FRAMES = {
    async look({ ask }) {
      const controls = controlsInView().map(([name]) => name)
      // Without a network the names alone are an answer, too.
      const texts = await import("@/features/pointing/words").catch(() => null)
      send({ type: "answer", ask, controls, words: texts?.wordsOfControls(locale.locale) })
    },
    point({ ask, guide: id, steps }) {
      if (ask) return send({ type: "answer", ask, shown: point(steps, id) })
      if (id !== wanted.value) return
      wanted.value = ""
      if (!point(steps, id)) ElMessage.info(t("point.gone"))
    },
  }

  function connect() {
    clearTimeout(retry)
    if (socket || !needed.value) return
    const current = openSocket(PATH)
    socket = current
    current.onopen = () => {
      retryMs = RETRY_MIN_MS
      send(here.value)
      if (guide.id) send(told.value)
      if (wanted.value) send({ type: "take", guide: wanted.value })
    }
    current.onmessage = ({ data }) => {
      const frame = JSON.parse(data)
      FRAMES[frame.type]?.(frame)
    }
    current.onclose = () => {
      if (current !== socket) return
      socket = null
      retry = setTimeout(connect, retryMs)
      retryMs = Math.min(retryMs * 2, RETRY_MAX_MS)
    }
  }

  function disconnect() {
    clearTimeout(retry)
    const current = socket
    socket = null
    current?.close()
  }

  const told = computed(() => ({
    type: "guide",
    guide: guide.id,
    at: progress.value.at,
    ended: guide.ended,
  }))

  const onVisibility = () => (visible.value = document.visibilityState === "visible")
  // Of two windows side by side, the one used last is where the user is.
  const onFocus = () => send(here.value)
  document.addEventListener("visibilitychange", onVisibility)
  window.addEventListener("focus", onFocus)
  const stopScope = watchRuntimeScope(() => {
    disconnect()
    connect()
  })
  watch(needed, (now) => (now ? connect() : disconnect()), { immediate: true })
  watch(here, send)
  watch(told, (now) => now.guide && send(now))
  watch(wanted, (id) => id && send({ type: "take", guide: id }))
  const look = setTimeout(() => {
    for (const store of [gems, symbionts]) if (!store.loaded) void store.load()
  }, LOOK_AFTER_MS)

  onBeforeUnmount(() => {
    clearTimeout(look)
    document.removeEventListener("visibilitychange", onVisibility)
    window.removeEventListener("focus", onFocus)
    stopScope()
    disconnect()
  })
}
