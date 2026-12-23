<template>
  <!-- v2 macro shell only — handles every viewport size via density
       auto-detect. The dedicated v1 NavRail and the /mobile/* page
       tree both retired in this release; bookmarks to the old URLs
       are caught by the router guard in main.js and rewritten to
       canonical equivalents. -->
  <div class="kt-app overflow-hidden bg-warm-50 dark:bg-warm-950" :class="{ 'kt-app--phone': isCompact }">
    <AuthGate>
      <MacroShell />
      <DeviceRequest />
    </AuthGate>
    <CommandPalette />
    <ShortcutHelp />
    <OverlayLayer />
    <DesktopOpenHost />
    <DesktopFirstRun v-if="desktop" />
    <DesktopBackendBanner />
    <AddressClosedBar />
    <UpdateBar />
    <UpdateProgress />
    <DeepLinkInstallDialog />
    <ToastCenter />
    <HostsSheet v-if="hostPickerOpen" @close="hostPickerOpen = false" />
    <WorkspaceResumeDialog />
    <ResumeImagesDialog />
    <AdminTokenModal v-if="auth.pendingAdminPrompt" />
    <LoginPromptModal v-if="auth.pendingLoginPrompt && !auth.gate" />
  </div>
</template>

<script setup>
import { onBeforeUnmount, ref, watch } from "vue"

import AuthGate from "@/components/auth/AuthGate.vue"
import AddressClosedBar from "@/components/chrome/AddressClosedBar.vue"
import CommandPalette from "@/components/chrome/CommandPalette.vue"
import DesktopBackendBanner from "@/components/chrome/DesktopBackendBanner.vue"
import ShortcutHelp from "@/components/chrome/ShortcutHelp.vue"
import UpdateBar from "@/components/chrome/update/UpdateBar.vue"
import UpdateProgress from "@/components/chrome/update/UpdateProgress.vue"
import ToastCenter from "@/components/chrome/ToastCenter.vue"
import DeepLinkInstallDialog from "@/components/shell/DeepLinkInstallDialog.vue"
import DesktopOpenHost from "@/components/shell/DesktopOpenHost.vue"
import MacroShell from "@/components/shell/MacroShell.vue"
import ResumeImagesDialog from "@/components/shell/modals/ResumeImagesDialog.vue"
import WorkspaceResumeDialog from "@/components/shell/modals/WorkspaceResumeDialog.vue"
import OverlayLayer from "@/ext/OverlayLayer.vue"
import { useDesktopPublisher } from "@/ext/desktopContext"
import { useWorkContext } from "@/ext/workContext"
import { useArtifactDetector } from "@/composables/useArtifactDetector"
import { useAutoTriggers } from "@/composables/useAutoTriggers"
import { useBuiltinCommands } from "@/composables/useBuiltinCommands"
import { useConnectIntent } from "@/composables/useConnectIntent"
import { useDensity } from "@/composables/useDensity"
import { useDesktopCommands } from "@/composables/useDesktopCommands"
import { useDesktopMenu } from "@/composables/useDesktopMenu"
import { useKeepAwake } from "@/composables/useKeepAwake"
import { useSoftKeyboard } from "@/composables/useSoftKeyboard"
import { useWindowChrome } from "@/composables/useWindowChrome"
import { useDesktopTrayItems } from "@/composables/useDesktopTrayItems"
import { useDesktopTrayMenu } from "@/composables/useDesktopTrayMenu"
import { useDesktopPopout } from "@/composables/useDesktopPopout"
import { useDesktopSummon } from "@/composables/useDesktopSummon"
import { useDocumentAttention } from "@/composables/useDocumentAttention"
import { useAttentionEffects } from "@/composables/useAttentionEffects"
import { useKeyboardShortcuts } from "@/composables/useKeyboardShortcuts"
import { provideCodePin } from "@/public/chat/codePin"
import { useAccess } from "@/composables/useAccess"
import { useAuthStore } from "@/stores/auth"
import { useCanvasStore } from "@/stores/canvas"
import { useInstancesStore } from "@/stores/instances"
import { useLocaleStore } from "@/stores/locale"
import { useThemeStore } from "@/stores/theme"
import { useTabsStore } from "@/stores/tabs"
import { installDeepLinks } from "@/utils/deepLink"
import { installExternalLinkGuard } from "@/utils/externalLinks"
import { hasDesktopHost } from "@/utils/hostBridge"
import { lazyView } from "@/utils/lazyView"

const DeviceRequest = lazyView(() => import("@/components/settings/remote/DeviceRequest.vue"), { prefetch: false, quiet: true })
const HostsSheet = lazyView(() => import("@/components/hosts/HostsSheet.vue"))
const AdminTokenModal = lazyView(() => import("@/components/auth/AdminTokenModal.vue"))
const DesktopFirstRun = lazyView(() => import("@/components/chrome/DesktopFirstRun.vue"), { prefetch: false })
const LoginPromptModal = lazyView(() => import("@/components/auth/LoginPromptModal.vue"))

useDesktopPublisher(
  () => useWorkContext({ local: true, retainLast: true, includeSpeech: true }),
  () => useTabsStore().activeTab?.kind === "attach",
)
const openOverlaySettings = (event) => {
  const section = event.detail?.section
  if (section === "ext:virtual-pet/pets" || section === "overlays") useTabsStore().openTab({ kind: "settings", id: "settings", section })
}
window.addEventListener("kt:overlay-settings", openOverlaySettings)
onBeforeUnmount(() => window.removeEventListener("kt:overlay-settings", openOverlaySettings))

const desktop = hasDesktopHost()
const theme = useThemeStore()
const locale = useLocaleStore()
const { isCompact } = useDensity()

theme.init()
locale.init()

// Theme keeps separate desktop/mobile zoom levels; sync the active
// one off the density signal (compact = mobile zoom, otherwise =
// desktop zoom). v1 used route-based detection; v2 derives it from
// the same density composable the shell does.
watch(isCompact, (compact) => theme.setMobileMode(compact), { immediate: true })

const auth = useAuthStore()
watch(
  () => auth.ready,
  (ready) => ready && auth.openInvitation(),
  { immediate: true },
)

useAccess()

const instances = useInstancesStore()
instances.fetchAll()

useKeyboardShortcuts()
useSoftKeyboard()
useDesktopSummon()
useDesktopPopout()
useDesktopCommands()
useKeepAwake()
useWindowChrome()
useDesktopMenu()
useDesktopTrayItems()
useDesktopTrayMenu()
useDocumentAttention()
useAttentionEffects()
useBuiltinCommands()
useAutoTriggers()
useArtifactDetector()
provideCodePin((block) => useCanvasStore().pinBlock(block))

// Host picker state — accessed by ``HostChip`` via a global
// event so we don't have to thread a prop through every shell
// component.  The chip dispatches ``kt-open-host-picker`` on click.
const hostPickerOpen = ref(false)
const tabs = useTabsStore()

function openHostPicker() {
  hostPickerOpen.value = true
}

function openSavedSessionHistory(event) {
  const name = event.detail?.sessionName
  if (!name) return
  tabs.openTab({ kind: "saved-sessions", id: "saved-sessions" })
  tabs.openTab({ kind: "session-viewer", id: `session:${name}`, name })
}

if (typeof window !== "undefined") {
  window.addEventListener("kt-open-host-picker", openHostPicker)
  window.addEventListener("kt:open-saved-session-history", openSavedSessionHistory)
  // Backstop for anchors the markdown renderers don't own: the pywebview
  // shell has no back button, so a same-window external navigation is a
  // dead end.
  const uninstallExternalLinkGuard = installExternalLinkGuard()
  const uninstallDeepLinks = installDeepLinks()
  // Opens for a ``ktconnect://`` link of the Android app or of the page's own
  // address; the sheet's own watcher takes the link.
  const { pendingUri } = useConnectIntent()
  watch(
    pendingUri,
    (uri) => {
      if (uri) hostPickerOpen.value = true
    },
    { immediate: true },
  )
  onBeforeUnmount(() => {
    window.removeEventListener("kt-open-host-picker", openHostPicker)
    window.removeEventListener("kt:open-saved-session-history", openSavedSessionHistory)
    uninstallExternalLinkGuard()
    uninstallDeepLinks()
  })
}
</script>
