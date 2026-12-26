/** Whether this device may show notifications of the app, and the way to allow them. */

import { computed, onBeforeUnmount, onMounted, ref } from "vue"

import { requestNotificationPermission } from "@/features/attention/store/useAttentionEffects"
import { pushWay } from "@/features/attention/push/way"
import { useAttentionPrefs } from "@/state/attention/attentionPrefs"
import { inEditor } from "@/platform/desktop/vscode/editor"
import { appHands, handAndHear, inPhoneApp } from "@/platform/device/phoneApp"
import { desktopCapabilities, hasDesktopHost, onHostReady } from "@/platform/desktop/hostBridge"

function readPermission() {
  if (hasDesktopHost()) return "desktop"
  if (inEditor()) return "granted"
  if (appHands()) return pushWay().permission()
  if (inPhoneApp()) return "app"
  if (window.isSecureContext === false) return "unsupported"
  // Safari on an iPhone or iPad has notifications only for a page of the home screen.
  if (typeof Notification === "undefined")
    return navigator.standalone === false ? "homescreen" : "unsupported"
  return Notification.permission || "default"
}

/**
 * `permission` is what the browser says, `homescreen`, `desktop` or `app` (that of a phone). `mode` is what can be done here:
 * `request` asks the browser, `switch` turns them on or off, `none` leaves nothing to do.
 * `available` says whether they are on and shown. `marks` says whether the desktop app
 * marks its window instead.
 */
export function useNotificationAccess() {
  const prefs = useAttentionPrefs()
  const desktop = ref(hasDesktopHost())
  const hostShows = ref(false)
  const hostMarks = ref(false)
  const permission = ref(readPermission())
  const asking = ref(false)

  const allowed = computed(() => (desktop.value ? hostShows.value : permission.value === "granted"))
  const available = computed(() => prefs.state.systemNotifications && allowed.value)
  const marks = computed(() => hostMarks.value && prefs.state.desktopAttention)
  const mode = computed(() => {
    if (allowed.value) return "switch"
    return !desktop.value && permission.value === "default" ? "request" : "none"
  })

  async function request() {
    if (desktop.value) return
    asking.value = true
    try {
      permission.value = appHands()
        ? (await handAndHear("allow", {}, "allowed")).notices
        : await requestNotificationPermission()
      if (!appHands()) prefs.set("systemNotifications", permission.value === "granted")
    } finally {
      asking.value = false
    }
  }

  async function detectDesktop() {
    if (!hasDesktopHost()) return
    desktop.value = true
    permission.value = "desktop"
    const host = await desktopCapabilities()
    hostShows.value = host?.notifications === true
    hostMarks.value = host?.nativeAttention === true
  }

  let stopHostReady = () => {}
  onMounted(() => (stopHostReady = onHostReady(detectDesktop)))
  onBeforeUnmount(() => stopHostReady())

  return { desktop, hostShows, permission, asking, available, marks, mode, request }
}
