/**
 * Tells the managers of this KT (Gems, outside agents) where the user is in the page, and
 * shows what one of them points at.
 *
 * The socket is open while there is a manager, or while a link asks for its guide. The
 * frames are those of `studio/manage/point/pages.py`; what the user types is not in them.
 */

import { computed, onBeforeUnmount, ref, watch } from "vue"
import { ElMessage } from "element-plus"

import { useGemsStore } from "@/state/gems/gems"
import { controlsInView, guide, point, progress } from "@/features/pointing/pointing"
import { wanted } from "@/features/places/wanted"
import { activeSection } from "@/state/settings/settingsNav"
import { useTabsStore } from "@/state/tabs/tabs"
import { useSymbiontsStore } from "@/features/symbionts/store/symbionts"
import { useShellKind } from "@/platform/device/useShellKind"
import { useI18n } from "@/platform/i18n/i18n"
import { useLocaleStore } from "@/platform/i18n/locale"
import { lastingSocket } from "@/platform/ws/lastingSocket"
import { openSocket } from "@/platform/ws/wsUrl"

const PATH = "/ws/page"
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

  const line = lastingSocket(() => openSocket(PATH), {
    opened() {
      // A page that says where it is gets the guide that no page has: what this one shows goes first.
      if (guide.id) send(told.value)
      if (wanted.value) send({ type: "take", guide: wanted.value })
      send(here.value)
    },
    message({ data }) {
      const frame = JSON.parse(data)
      FRAMES[frame.type]?.(frame)
    },
  })
  const { send } = line

  const FRAMES = {
    async look({ ask }) {
      const controls = controlsInView().map(([name]) => name)
      // Without a network the names alone are an answer, too.
      const texts = await import("@/features/pointing/words").catch(() => null)
      send({ type: "answer", ask, controls, words: texts?.wordsOfControls(locale.locale) })
    },
    async point({ ask, guide: id, steps, lesson }) {
      if (ask) return send({ type: "answer", ask, ...(await begin(id, steps, lesson)) })
      if (id !== wanted.value) return
      wanted.value = ""
      const { shown, missing } = await begin(id, steps, lesson)
      if (!shown) ElMessage.info(t(missing ? `lesson.needs.${missing}` : "point.gone"))
    },
  }

  /** Show the steps of a manager, or a lesson of the page: `{shown, missing}`. */
  async function begin(id, steps, lesson) {
    if (!lesson) return { shown: point(steps, id) }
    try {
      const { showLesson } = await import("@/features/pointing/lessons/lessons")
      const missing = await showLesson(lesson, id)
      return { shown: !missing, missing }
    } catch {
      return { shown: false }
    }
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
  watch(needed, (now) => (now ? line.open() : line.close()), { immediate: true })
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
    line.close()
  })
}
