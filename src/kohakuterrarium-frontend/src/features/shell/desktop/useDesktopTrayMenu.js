import { onBeforeUnmount, onMounted, watch } from "vue"

import { OPEN_WORKSPACE_EVENT } from "@/features/shell/desktop/useDesktopOpen"
import { toggleHud } from "@/ext/hud"
import { useConversationsStore } from "@/state/sessions/conversations"
import { useInstancesStore } from "@/state/sessions/instances"
import { useSessionNames } from "@/state/sessions/names/useSessionNames"
import { bySession, openCount } from "@/features/waiting/model"
import { useWaiting } from "@/features/waiting/useWaiting"
import { openSessionScope } from "@/features/attention/attentionNavigation"
import {
  hasDesktopHost,
  onHostReady,
  pickFolderNative,
  setTraySessions,
} from "@/platform/desktop/hostBridge"
import { useI18n } from "@/platform/i18n/i18n"

export const TRAY_ACTION_EVENT = "kt:desktop-tray-action"
const PUSH_DELAY_MS = 250
// About as wide as the longest fixed line of the menu.
const TITLE_COLUMNS = 36
const WIDE =
  /[\u1100-\u115f\u2e80-\ua4cf\uac00-\ud7a3\uf900-\ufaff\ufe30-\ufe6f\uff00-\uff60\uffe0-\uffe6\u{1f300}-\u{1faff}\u{20000}-\u{3fffd}]/u

/** `title` on one line of at most `TITLE_COLUMNS`, a Chinese character being two, with an ellipsis where it was cut. */
export function shortTitle(title) {
  const line = title.replace(/\s+/g, " ").trim()
  let columns = 0
  let kept = ""
  let short = ""
  for (const char of line) {
    columns += WIDE.test(char) ? 2 : 1
    if (columns > TITLE_COLUMNS) return `${short.trimEnd()}…`
    kept += char
    if (columns < TITLE_COLUMNS) short = kept
  }
  return line
}

/** The tray's session entries: those of `asks`, with how much waits there, then every listed session not in `left`. */
export function buildTrayModel(asks, instances, whereAsked, left = new Set(), nameOf = () => "") {
  const waiting = bySession(asks).map(({ id, items }) => {
    const count = openCount(items)
    return { id, label: `${whereAsked(items[0])}${count > 1 ? ` (${count})` : ""}` }
  })
  const sessions = []
  for (const instance of instances) {
    const id = instance.graph_id || instance.id
    const label = nameOf(id) || instance.session_name || instance.config_name || id
    if (id && !left.has(id) && !sessions.some((entry) => entry.id === id))
      sessions.push({ id, label: shortTitle(label) })
  }
  return { waiting, sessions }
}

/** Build the localized tray menu labels and raw backend summary templates. */
export function buildTrayLabels(t) {
  return {
    show: t("tray.show"),
    waiting: t("tray.waiting"),
    sessions: t("tray.sessions"),
    newSession: t("tray.newSession"),
    openFolder: t("tray.openFolder"),
    toggleHud: t("tray.toggleHud"),
    restartBackend: t("tray.restartBackend"),
    exportDiagnostics: t("tray.exportDiagnostics"),
    quit: t("tray.quit"),
    backendRunning: t("tray.backendRunning"),
    backendPhase: t("tray.backendPhase"),
    phaseStarting: t("tray.phase.starting"),
    phaseRunning: t("tray.phase.running"),
    phaseRestarting: t("tray.phase.restarting"),
    phaseFailed: t("tray.phase.failed"),
  }
}

/** Keep the tray menu's session entries current and carry out what the user picks there. */
export function useDesktopTrayMenu() {
  const instances = useInstancesStore()
  const conversations = useConversationsStore()
  const { nameOf } = useSessionNames()
  const { t, locale } = useI18n()
  const waiting = useWaiting()
  let stopHostReady = () => {}
  let stopWatch = () => {}
  let timer = null
  let sent = ""

  function whoAsks(item) {
    const later = item.awayAt && t("interaction.getsLater", { machine: item.awayAt })
    return [waiting.whereAsked(item, shortTitle), later].filter(Boolean).join(" · ")
  }

  function model() {
    return {
      ...buildTrayModel(
        waiting.all.value,
        instances.list,
        whoAsks,
        conversations.keptRuntimeIds,
        nameOf,
      ),
      labels: buildTrayLabels(t),
    }
  }

  function push() {
    timer = null
    const next = model()
    const key = JSON.stringify(next)
    if (key === sent) return
    sent = key
    void setTraySessions(next)
  }

  function schedule() {
    if (timer === null && hasDesktopHost()) timer = setTimeout(push, PUSH_DELAY_MS)
  }

  async function onAction(event) {
    const { kind, id } = event.detail || {}
    if (kind === "new") {
      window.dispatchEvent(new CustomEvent(OPEN_WORKSPACE_EVENT, { detail: { path: "" } }))
    } else if (kind === "folder") {
      const path = await pickFolderNative({ title: t("studio.picker.title") })
      if (path) window.dispatchEvent(new CustomEvent(OPEN_WORKSPACE_EVENT, { detail: { path } }))
    } else if (kind === "hud") {
      toggleHud()
    } else if (kind === "session") {
      const asked = waiting.all.value.find((item) => item.sessionId === id)
      if (asked) void waiting.show(asked)
      else openSessionScope(id)
    }
  }

  onMounted(() => {
    stopHostReady = onHostReady(schedule)
    stopWatch = watch(
      () => [
        locale?.value,
        waiting.all.value,
        ...conversations.keptRuntimeIds,
        ...instances.list.map((it) => `${it.graph_id || it.id}:${nameOf(it.graph_id || it.id)}`),
      ],
      schedule,
    )
    window.addEventListener(TRAY_ACTION_EVENT, onAction)
  })
  onBeforeUnmount(() => {
    stopHostReady()
    stopWatch()
    if (timer !== null) clearTimeout(timer)
    window.removeEventListener(TRAY_ACTION_EVENT, onAction)
  })
}
