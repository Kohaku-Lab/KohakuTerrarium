/**
 * ``@kohakuterrarium/ui-sdk`` v1: the only contract between the dashboard
 * and package UI code. Package code imports it by its bare name; the page
 * import map points that name at ``/ext-shared/sdk.js``, which re-exports
 * this module. App stores and components are not part of the contract.
 *
 * Registration lives on the per-package handle (``kt``) passed to the
 * entry's ``register(kt)``; the composables below read dashboard context
 * from inside contribution components.
 */

import { computed, getCurrentInstance, inject, onUnmounted, ref } from "vue"
import { ElMessage, ElMessageBox } from "element-plus"

import {
  beginDrag,
  setOverlayInteractionRegions,
  hideOverlay,
  isOverlayVisible,
  moveOverlay,
  overlayBounds,
  overlays,
  resizeOverlay,
  showOverlay,
  toggleOverlay,
  viewport,
} from "@/ext/overlay/overlays"
import { setOverlayContentReady, windowLabel } from "@/ext/overlay/overlayWindows"
import { beginOverlayMove, useOverlayPointer } from "@/ext/overlay/overlayInput"
import { openExtensionTab } from "@/ext/host/registry"
import {
  EXTENSION_INJECT_KEY,
  FILE_VIEW_INJECT_KEY,
  GRAPH_NODE_INJECT_KEY,
  MESSAGE_BLOCK_INJECT_KEY,
  MESSAGE_CONTEXT_INJECT_KEY,
  OVERLAY_INJECT_KEY,
  OVERLAY_MODE_INJECT_KEY,
  OWNER_INJECT_KEY,
} from "@/ext/sdk/keys"
import { THEME_TOKENS } from "@/ext/sdk/theme"
import { injectScope } from "@/platform/scope/useScope"
import { useChatStore } from "@/features/chat/store/chat"
import { useHostsStore } from "@/platform/hosts/hosts"
import { useInstancesStore } from "@/features/shell/store/instances"
import { getRuntimeScope } from "@/platform/scope/runtimeScope"
import { useLocaleStore } from "@/platform/i18n/locale"
import { useTabsStore } from "@/features/shell/tabs/store/tabs"
import { useAuthStore } from "@/platform/hosts/auth"
import { useThemeStore } from "@/platform/theme/theme"
import {
  navigateMain,
  closeOverlayWindow,
  openOverlaySettings,
  setOverlayBounds,
  getOverlayBounds,
  getOverlayViewport,
  resizeOverlayWindow,
  startOverlayDrag,
} from "@/platform/desktop/hostBridge"

export { default as ActionButton } from "@/design/ActionButton.vue"
export { default as SettingsGroup } from "@/design/settings/SettingsGroup.vue"
export { default as SettingsRow } from "@/design/settings/SettingsRow.vue"
export { NewSessionDialog } from "@/features/shell/newSession/lazyDialog"
export { OwnerCallError } from "@/ext/host/ownerClient"
export { useWidget } from "@/features/chat/widgets/useWidget"
export { useWorkContext } from "@/ext/host/workContext"
export { SDK_VERSION, satisfiesRange } from "@/ext/sdk/version"
export {
  FRAME_MESSAGES,
  FRAME_PROTOCOL,
  FRAME_SUPPORTED,
  FrameIsolationUnsupportedError,
  createFrameBridge,
} from "@/ext/sdk/frameBridge"
export { THEME_TOKENS }

/** Identity helper that documents an entry's ``register(kt)`` function. */
export function defineExtension(register) {
  return register
}

/** The ``kt`` handle of the package that owns the calling component. */
export function useExtension() {
  const kt = inject(EXTENSION_INJECT_KEY, null)
  if (!kt) throw new Error("useExtension() must be called inside an extension contribution")
  return kt
}

/**
 * Talk to the module that owns the calling contribution (package, plugin,
 * tool or trigger). ``state`` follows ``ui_state()`` and ``"state"`` pushes;
 * ``call(action, args)`` runs ``ui_call``; ``on(event, fn)`` receives every
 * other ``ui_emit`` push and is removed with the component.
 */
export function useOwner() {
  const client = inject(OWNER_INJECT_KEY, null)
  if (!client) throw new Error("useOwner() must be called inside an extension contribution")
  client.start()
  const hasInstance = Boolean(getCurrentInstance())
  return {
    owner: client.owner,
    state: client.state,
    status: client.status,
    error: client.error,
    call: client.call,
    refresh: client.refresh,
    on(event, handler) {
      const off = client.on(event, handler)
      if (hasInstance) onUnmounted(off)
      return off
    },
  }
}

/** `useOverlay()` inside a native overlay window: the window is the overlay, positions are screen pixels. */
function useWindowOverlay(key) {
  const size = () => ({ width: window.innerWidth, height: window.innerHeight })
  const bounds = ref({ left: 0, top: 0, ...size() })
  let disposed = false
  const update = (box) => {
    if (!disposed && box)
      bounds.value = { left: box[0], top: box[1], width: box[2], height: box[3] }
  }
  const changed = (event) => update(event.detail)
  window.addEventListener("kt-overlay-native-bounds", changed)
  void getOverlayBounds().then(update)
  onUnmounted(() => {
    disposed = true
    window.removeEventListener("kt-overlay-native-bounds", changed)
  })
  const hide = async () => {
    hideOverlay(key)
    await closeOverlayWindow(windowLabel(key))
  }
  return {
    mode: "window",
    pointer: useOverlayPointer("window"),
    ready: (available = true) => {
      if (available)
        window.dispatchEvent(new CustomEvent("kt:overlay-content-ready", { detail: key }))
    },
    setHitRegions: (regions) =>
      window.dispatchEvent(new CustomEvent("kt-overlay-regions", { detail: regions })),
    visible: computed(() => true),
    bounds,
    getViewport: getOverlayViewport,
    show: () => {},
    hide,
    toggle: hide,
    move: (left, top) => setOverlayBounds(left, top, size().width, size().height),
    resize: (width, height) => resizeOverlayWindow(width, height),
    startDrag: (event) => {
      event?.preventDefault?.()
      return beginOverlayMove() || startOverlayDrag()
    },
  }
}

/**
 * Control the overlay the calling component is drawn in: ``visible`` and
 * ``bounds`` are refs; ``startDrag(event)`` moves a click-through overlay
 * from a ``pointerdown`` on any element of its own. In a native window
 * overlay ``move`` and ``resize`` use screen pixels. ``ready(false)`` marks
 * unavailable viewport content; ``ready()`` admits native creation/presentation.
 */
export function useOverlay() {
  const key = inject(OVERLAY_INJECT_KEY, null)
  if (!key) throw new Error("useOverlay() must be called inside an overlay contribution")
  if (inject(OVERLAY_MODE_INJECT_KEY, "app") === "window") return useWindowOverlay(key)
  const overlay = overlays.get(key)
  onUnmounted(() => setOverlayContentReady(overlay, false))
  return {
    mode: "app",
    pointer: useOverlayPointer("app"),
    ready: (available = true) => setOverlayContentReady(overlay, available),
    setHitRegions: (regions) => setOverlayInteractionRegions(key, regions),
    visible: computed(() => isOverlayVisible(key)),
    bounds: computed(() => overlayBounds(key)),
    getViewport: async () => {
      const box = overlayBounds(key)
      const left = Math.max(0, -box.left)
      const top = Math.max(0, -box.top)
      return [
        left,
        top,
        Math.max(0, Math.min(box.width, viewport.width - box.left) - left),
        Math.max(0, Math.min(box.height, viewport.height - box.top) - top),
      ]
    },
    show: () => showOverlay(key),
    hide: () => hideOverlay(key),
    toggle: () => toggleOverlay(key),
    move: (left, top) => moveOverlay(key, left, top),
    resize: (width, height) => resizeOverlay(key, width, height),
    startDrag: (event) => beginDrag(key, event, "move"),
  }
}

/**
 * The fenced block a message renderer is drawing: ``source`` is a ref to the
 * text between the fence lines, ``say(text)`` sends ``text`` as a user message.
 */
export function useMessageBlock() {
  const block = inject(MESSAGE_BLOCK_INJECT_KEY, null)
  if (!block) throw new Error("useMessageBlock() must be called inside a message renderer")
  return block
}

/**
 * The message a decorator is drawn beside, as a read-only ref:
 * `{ id, role, text, turn, tab }`.
 */
export function useMessage() {
  const message = inject(MESSAGE_CONTEXT_INJECT_KEY, null)
  if (!message) throw new Error("useMessage() must be called inside a message decorator")
  return message
}

/** The file a file view shows, as a read-only ref: `{ path, name, content, language }`. */
export function useFileView() {
  const file = inject(FILE_VIEW_INJECT_KEY, null)
  if (!file) throw new Error("useFileView() must be called inside a file view")
  return file
}

/** The node a graph badge or panel belongs to, as a read-only ref: `{ kind, id, name, sessionId }`. */
export function useGraphNode() {
  const node = inject(GRAPH_NODE_INJECT_KEY, null)
  if (!node) throw new Error("useGraphNode() must be called inside a graph badge or panel")
  return node
}

/** The backend host this dashboard is talking to. */
export function useHost() {
  const hosts = useHostsStore()
  const auth = useAuthStore()
  return computed(() => {
    const active = hosts.activeHost
    const user = active ? hosts.activeUser : auth.sameOriginUser
    const userId = user?.id || user?.username || null
    if (!active) return { id: null, name: "", url: "", sameOrigin: true, userId }
    return { id: active.id, name: active.name, url: active.url, sameOrigin: false, userId }
  })
}

/** The session the calling component is mounted in, or ``null`` outside one. */
export function useSession() {
  const scope = injectScope()
  const instances = useInstancesStore()
  return computed(() => {
    if (!scope) return null
    const match = (it) => it && (it.id === scope || it.graph_id === scope)
    const instance = match(instances.current)
      ? instances.current
      : instances.list.find(match) || null
    const creatures = (instance?.creatures || []).map((c) => ({
      id: c.creature_id || c.agent_id || c.name,
      name: c.name || c.creature_id,
    }))
    return { id: scope, instance, creatures }
  })
}

/** The focused creature of the surrounding session, or ``null``. */
export function useCreature() {
  const scope = injectScope()
  const chat = useChatStore(scope)
  return computed(() => {
    if (!scope) return null
    const name = chat.terrariumTarget
    return name ? { name, model: chat.activeCreatureInfo?.model || "" } : null
  })
}

/** Read-only events of the focused chat tab in the surrounding session. */
export function useSessionEvents() {
  const scope = injectScope()
  const chat = useChatStore(scope)
  return computed(() => {
    if (!scope || !chat.activeTab) return []
    return chat.eventsByTab?.[chat.activeTab] || []
  })
}

/** The active UI locale (``"en"``, ``"zh-TW"``, …). */
export function useLocale() {
  const locale = useLocaleStore()
  return computed(() => locale.locale)
}

/** Whether the dashboard is in dark mode; colors come from ``THEME_TOKENS``. */
export function useTheme() {
  const theme = useThemeStore()
  return { dark: computed(() => theme.dark), tokens: THEME_TOKENS }
}

export { hostInfo, notifyDesktop, openExternal } from "@/ext/host/hostServices"

/** Show a toast. ``type`` is ``info`` | ``success`` | ``warning`` | ``error``. */
export function notify(message, type = "info") {
  ElMessage({ message: String(message), type })
}

/** Ask a yes/no question; resolves ``true`` when confirmed. */
export async function confirm(message, title = "", options = {}) {
  try {
    await ElMessageBox.confirm(String(message), title, { type: "warning", ...options })
    return true
  } catch (_cancelled) {
    return false
  }
}

/**
 * Open a tab. ``"<package>/<id>"`` opens a package tab contribution;
 * an object is a core tab spec such as ``{ kind: "settings", id: "settings" }``.
 */
export function openTab(target) {
  if (new URLSearchParams(location.search).get("kt_overlay") === "ext:virtual-pet/pet")
    return target?.kind === "settings" ? openOverlaySettings(target.section) : false
  if (new URLSearchParams(location.search).has("kt_overlay"))
    return navigateMain(typeof target === "string" ? { kind: "extension", id: target } : target)
  if (typeof target === "string") return openExtensionTab(target)
  return useTabsStore().openTab(target)
}

/** Open a live chat and focus a creature by ID, source name or the privileged `root` alias. */
export async function openChat({ sessionId, creatureId } = {}, { signal } = {}) {
  if (!sessionId || signal?.aborted) return false
  if (new URLSearchParams(location.search).get("kt_overlay") === "ext:virtual-pet/pet") return false
  if (new URLSearchParams(location.search).has("kt_overlay"))
    return navigateMain({ kind: "attach", sessionId, creatureId })
  const scope = getRuntimeScope()
  const instance = await useInstancesStore().fetchOne(sessionId)
  if (scope !== getRuntimeScope() || signal?.aborted) return false
  const creatures = instance?.creatures || []
  const creature =
    creatureId &&
    (creatures.find((item) => item.creature_id === creatureId) ||
      creatures.find((item) => (creatureId === "root" ? item.is_root : item.name === creatureId)))
  if (!instance || (creatureId && !creature)) throw new Error("Conversation is no longer available")
  const initialTab = creature ? (creature.is_root ? "root" : creature.name) : null
  useTabsStore().openTab({
    kind: "attach",
    id: `attach:${sessionId}`,
    target: sessionId,
    initialTab,
    config_name: instance.config_name,
  })
  if (initialTab) useChatStore(sessionId).openTab(initialTab)
  return true
}
