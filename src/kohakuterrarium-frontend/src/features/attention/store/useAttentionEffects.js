import { onBeforeUnmount, onMounted, watch } from "vue"

import { dispatchToChannels } from "@/ext/kinds/notificationChannels"
import {
  attentionOverview,
  firstAttentionTarget,
  subscribeAttention,
  subscribeAttentionEdges,
  totalAttention,
} from "@/features/attention/store/attention"
import { isHeard } from "@/features/attention/heard"
import { claim } from "@/features/attention/store/claim"
import { onNoticeTapped, readyNotices, showNotice } from "@/features/attention/store/noticeWorker"
import { useShellSettings } from "@/platform/desktop/useShellSettings"
import { useAttentionPrefs } from "@/features/attention/store/attentionPrefs"
import { chatStoreOf } from "@/features/chat/store/chatStores"
import { showActionToast } from "@/features/attention/actionNotification"
import {
  attentionTargetLabel,
  navigateToAttention,
  whoAsks,
} from "@/features/attention/attentionNavigation"
import {
  desktopCapabilities,
  hasDesktopHost,
  hostSupports,
  onHostReady,
  requestDesktopAttention as requestHostAttention,
  setAttentionState,
  showDesktopNotification,
} from "@/platform/desktop/hostBridge"
import { say } from "@/platform/announce/say"
import { inEditor, onEditor, tellEditor } from "@/platform/desktop/vscode/editor"
import { confirmWords } from "@/features/shell/waiting/approval"
import { useI18n } from "@/platform/i18n/i18n"

const AUDIO_UNLOCK_EVENT = "kt:attention-audio-unlock"
const RUNG = "kt.attention.rung"
const FOCUS_ATTENTION_EVENT = "kt:desktop-focus-attention"

export function requestAttentionAudioUnlock() {
  document.dispatchEvent(new Event(AUDIO_UNLOCK_EVENT))
}

export async function requestNotificationPermission() {
  if (typeof Notification === "undefined" || !window.isSecureContext) return "unsupported"
  try {
    return await Notification.requestPermission()
  } catch {
    return "unsupported"
  }
}

// The browsers of phones and tablets show only the notifications of a worker.
const byFinger = () => !!window.matchMedia?.("(pointer: coarse)").matches

export function useAttentionEffects() {
  const prefs = useAttentionPrefs()
  const shell = useShellSettings()
  const { t } = useI18n()
  let unsubscribeEdges
  let unsubscribeAttention
  let desktopSurface = hasDesktopHost()
  let hostCapabilities = null
  let stopHostReady = () => {}
  let stopNotices = () => {}
  let audioContext = null
  let favicons = []
  let originalFavicons = []
  let pendingDesktopAttention = false
  let lastBadge = ""
  const heard = new Set()
  // What a message VS Code shows is about, by its number.
  const shownByEditor = new Map()
  let editorStops = []

  async function detectDesktopSurface() {
    if (!hasDesktopHost()) return
    desktopSurface = true
    hostCapabilities = await desktopCapabilities()
    if (hostCapabilities && pendingDesktopAttention) {
      pendingDesktopAttention = false
      requestDesktopAttention()
    }
    publishTrayBadge()
  }

  function unlockAudio() {
    if (!prefs.state.attentionSound) return
    const AudioContext = window.AudioContext || window.webkitAudioContext
    if (!AudioContext) return
    try {
      audioContext ||= new AudioContext()
      if (audioContext.state !== "running") void audioContext.resume?.().catch(() => {})
    } catch {
      audioContext = null
    }
  }

  function playSound(kind) {
    const enabled =
      prefs.state.attentionSound &&
      ((kind === "waiting-input" && prefs.state.soundWaiting) ||
        (kind === "completed" && prefs.state.soundCompletion))
    if (!enabled || !audioContext || audioContext.state !== "running") return
    try {
      const oscillator = audioContext.createOscillator()
      const gain = audioContext.createGain()
      const start = audioContext.currentTime
      oscillator.frequency.value = kind === "waiting-input" ? 880 : 660
      gain.gain.setValueAtTime(0.0001, start)
      gain.gain.exponentialRampToValueAtTime(0.06, start + 0.01)
      gain.gain.exponentialRampToValueAtTime(0.0001, start + 0.12)
      oscillator.connect(gain)
      gain.connect(audioContext.destination)
      oscillator.start(start)
      oscillator.stop(start + 0.13)
    } catch {
      // Audio is best-effort and must not affect other reminder channels.
    }
  }

  const labelOf = (event) => event.target || attentionTargetLabel(event)

  /** Whether the user wants to be notified of this; what a Gem tells is set at the Gem. */
  const wanted = (event) =>
    event.kind === "told" ||
    (event.kind === "waiting-input" && prefs.state.notifyWaiting) ||
    (event.kind === "completed" && prefs.state.notifyCompletion)

  function notificationContent(event) {
    if (event.kind === "told")
      return { title: event.title, body: prefs.state.notificationPreview ? event.body : "" }
    const waiting = event.kind === "waiting-input"
    const target = labelOf(event)
    const title = waiting
      ? t("attention.notify.waitingTitle")
      : t("attention.notify.completedTitle")
    // An approval says its question in the language of the page.
    const words = event.tool ? confirmWords(event, t).prompt : event.summary
    const summary = (prefs.state.notificationPreview && words) || ""
    const body = waiting
      ? summary
        ? t("attention.notify.waitingBodySummary", { target, summary })
        : t("attention.notify.waitingBody", { target })
      : summary
        ? t("attention.notify.completedBodySummary", { target, summary })
        : t("attention.notify.completedBody", { target })
    return { title, body }
  }

  const told = (event) => {
    const { title, body } = notificationContent(event)
    return event.kind === "told" ? [title, body].filter(Boolean).join(": ") : body
  }

  /** A question of the conversation on screen: what is asked, and the answers there are. */
  function questionHere(event) {
    const { prompt, options } = event.tool ? confirmWords(event, t) : { options: event.options }
    const labels = event.choices?.length ? event.choices : (options || []).map(({ label }) => label)
    if (event.takesYes) labels.push(t("question.yes"), t("question.no"))
    const asked = t("said.asks", { name: whoAsks(event), text: prompt || event.summary || "" })
    return labels.length ? `${asked}\n${t("said.answers", { list: labels.join(", ") })}` : asked
  }

  function show(event) {
    if (event.open) event.open()
    else navigateToAttention(event)
  }

  const mayNotify = () =>
    prefs.state.systemNotifications &&
    window.isSecureContext &&
    typeof Notification !== "undefined" &&
    Notification.permission === "granted"

  function notifyBrowser(event) {
    if (desktopSurface || !mayNotify()) return
    if (!wanted(event)) return

    const { title, body } = notificationContent(event)
    if (!byFinger()) {
      try {
        const notification = new Notification(title, { body })
        notification.onclick = () => {
          window.focus()
          show(event)
          notification.close()
        }
        return
      } catch {
        // This browser leaves notifications to a worker.
      }
    }
    showNotice(title, body, event).catch((err) => console.warn("Notification not shown:", err))
  }

  function notifyEditor(event) {
    if (!inEditor() || !prefs.state.systemNotifications || !wanted(event)) return
    const id = shownByEditor.size + 1
    shownByEditor.set(id, event)
    const { title, body } = notificationContent(event)
    // The other bodies name their creature; here the title does.
    const text = event.kind === "told" ? [title, body].filter(Boolean).join(": ") : body
    tellEditor("notify", { id, text })
  }

  function notifyDesktop(event) {
    if (
      !desktopSurface ||
      hostCapabilities?.notifications !== true ||
      !prefs.state.systemNotifications
    ) {
      return
    }
    if (!wanted(event)) return
    const actions = toastActions(event)
    if (actions.length) {
      void notifyWithActions(event, actions)
      return
    }
    const { title, body } = notificationContent(event)
    void showDesktopNotification(title, body)
  }

  /** The buttons a notification may carry: answers that do not need a second look. */
  function toastActions(event) {
    if (
      event.kind !== "waiting-input" ||
      hostCapabilities?.notificationActions !== true ||
      shell.settings.value?.notifyActions !== true
    ) {
      return []
    }
    return (event.options || []).filter((option) => option.style !== "secondary")
  }

  async function notifyWithActions(event, actions) {
    const target = labelOf(event)
    const detail = prefs.state.notificationPreview ? event.detail : ""
    const { prompt, options } = confirmWords({ ...event, options: actions }, t)
    const shown = await showActionToast(
      {
        title: prompt || t("attention.notify.waitingTitle"),
        body: [target, detail].filter(Boolean).join(" · "),
        actions: options.map(({ id, label }) => ({ id, label })),
      },
      (id) => {
        const answered = id && chatStoreOf(event.scope)?.submitUIReply(event.tab, event.eventId, id)
        if (!answered) show(event)
      },
    )
    if (!shown) {
      const content = notificationContent(event)
      void showDesktopNotification(content.title, content.body)
    }
  }

  function requestDesktopAttention() {
    if (!desktopSurface || !prefs.state.desktopAttention) return
    if (!hostSupports("request_desktop_attention")) return
    if (hostCapabilities === null) {
      pendingDesktopAttention = true
      return
    }
    if (hostCapabilities.nativeAttention !== true) return
    void requestHostAttention()
  }

  function forwardToChannels(event) {
    if (!wanted(event)) return
    const { title, body } = notificationContent(event)
    const target = event.kind === "told" ? event.title : labelOf(event)
    void dispatchToChannels({ kind: event.kind, title, body, target })
  }

  function onEdge(event) {
    const asks = event.kind === "waiting-input" && Boolean(event.eventId)
    // The list of sessions and the stream of a chat can both report a question.
    if (asks && heard.has(event.eventId)) return
    if (asks) heard.add(event.eventId)
    forwardToChannels(event)
    const inactive = document.hidden || !document.hasFocus()
    if (inactive && (!asks || claim(RUNG, event.eventId))) {
      requestDesktopAttention()
      notifyBrowser(event)
      notifyDesktop(event)
      notifyEditor(event)
    }
    if (!inactive && (asks || !isHeard(event.scope, event.tab))) {
      say(asks && isHeard(event.scope, event.tab) ? questionHere(event) : told(event), {
        urgent: asks,
      })
    }
    playSound(event.kind)
  }

  function publishTrayBadge() {
    if (!inEditor() && (!desktopSurface || hostCapabilities?.trayBadge !== true)) return
    const overview = attentionOverview()
    const key = JSON.stringify(overview)
    if (key === lastBadge) return
    lastBadge = key
    if (inEditor()) tellEditor("status", { counts: overview })
    else void setAttentionState(overview)
  }

  function openFirstAttention() {
    const target = firstAttentionTarget()
    if (target) navigateToAttention(target)
  }

  function updateFavicon() {
    publishTrayBadge()
    if (favicons.length === 0) return
    const summary = totalAttention()
    const showBadge = prefs.state.faviconBadge && (summary.pending > 0 || summary.completed > 0)
    const label =
      summary.pending > 0 ? "!" : summary.completed > 9 ? "9+" : String(summary.completed)
    const badgeUrl = showBadge
      ? faviconDataUrl(label, summary.pending > 0 ? "#dc2626" : "#2563eb")
      : null
    favicons.forEach((favicon, index) => {
      const href = badgeUrl ?? originalFavicons[index]
      if (favicon.getAttribute("href") !== href) favicon.setAttribute("href", href)
    })
  }

  onMounted(() => {
    favicons = [...document.querySelectorAll('link[rel~="icon"]')]
    originalFavicons = favicons.map((favicon) => favicon.getAttribute("href"))
    unsubscribeEdges = subscribeAttentionEdges(onEdge)
    unsubscribeAttention = subscribeAttention(updateFavicon)
    document.addEventListener("pointerdown", unlockAudio, { passive: true })
    document.addEventListener("keydown", unlockAudio)
    document.addEventListener(AUDIO_UNLOCK_EVENT, unlockAudio)
    stopHostReady = onHostReady(detectDesktopSurface)
    stopNotices = onNoticeTapped(({ event, scope, tab }) => show(event || { scope, tab }))
    if (mayNotify() && byFinger())
      readyNotices().catch((err) => console.warn("No notifications here:", err))
    window.addEventListener(FOCUS_ATTENTION_EVENT, openFirstAttention)
    editorStops = [
      onEditor("attend", openFirstAttention),
      onEditor("notified", ({ id }) => shownByEditor.has(id) && show(shownByEditor.get(id))),
    ]
    updateFavicon()
  })

  onBeforeUnmount(() => {
    unsubscribeEdges?.()
    unsubscribeAttention?.()
    document.removeEventListener("pointerdown", unlockAudio)
    document.removeEventListener("keydown", unlockAudio)
    document.removeEventListener(AUDIO_UNLOCK_EVENT, unlockAudio)
    stopHostReady()
    stopNotices()
    editorStops.forEach((stop) => stop())
    window.removeEventListener(FOCUS_ATTENTION_EVENT, openFirstAttention)
    favicons.forEach((favicon, index) => {
      const original = originalFavicons[index]
      if (original !== null) favicon.href = original
    })
    void audioContext?.close?.().catch(() => {})
  })

  watch(() => prefs.state.faviconBadge, updateFavicon)
}

function faviconDataUrl(label, color) {
  const escaped = label.replace(/[&<>"']/g, "")
  const svg = `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 32 32"><rect width="32" height="32" rx="8" fill="#1f2937"/><circle cx="23" cy="9" r="9" fill="${color}"/><text x="23" y="13" text-anchor="middle" font-family="sans-serif" font-size="11" font-weight="700" fill="white">${escaped}</text><text x="9" y="23" text-anchor="middle" font-family="sans-serif" font-size="18" fill="white">K</text></svg>`
  return `data:image/svg+xml,${encodeURIComponent(svg)}`
}
