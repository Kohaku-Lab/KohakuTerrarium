<template>
  <div class="kt-app overflow-hidden bg-warm-50 dark:bg-warm-950" :class="{ 'kt-app--phone': isCompact }">
    <AuthGate>
      <MacroShell @vue:mounted="goToFirstPlace" />
      <DeviceRequest />
      <NodeStoppedBar />
      <DiskFullBar />
      <ConvertingBar />
      <LeftBehindBar />
      <ReplacedBar />
      <AtHand v-if="atHand" />
    </AuthGate>
    <CommandPalette />
    <ShortcutHelp />
    <OverlayLayer />
    <DesktopOpenHost />
    <DesktopFirstRun v-if="desktop" />
    <AddressClosedBar />
    <ServerBars />
    <LostComputer v-if="lostComputer" />
    <UpdateBar />
    <EditorBar v-if="framed" />
    <UpdateProgress />
    <DeepLinkInstallDialog />
    <CreatureLook v-if="lookAsked" />
    <BudDialog v-if="budAsked" />
    <GiveDialog v-if="given.asking" />
    <ToastCenter />
    <PagePointer />
    <HostsSheet v-if="hostPickerOpen" :first="hostPage" @close="hostPickerOpen = false" />
    <WorkspaceResumeDialog />
    <ResumeImagesDialog />
    <AdminTokenModal v-if="auth.pendingAdminPrompt" />
    <LoginPromptModal v-if="auth.asksOverPage" />
  </div>
</template>

<script setup>
import { onBeforeUnmount, ref, watch } from "vue"

import { choosePhone, lostComputer, useAppPlace } from "@/features/accounts/hosts/places/useAppPlace"
import AuthGate from "@/features/accounts/auth/AuthGate.vue"
import AddressClosedBar from "@/features/shell/macro/AddressClosedBar.vue"
import ServerBars from "@/features/shell/macro/ServerBars.vue"
import CommandPalette from "@/features/shell/palette/CommandPalette.vue"
import ConvertingBar from "@/features/shell/macro/ConvertingBar.vue"
import DiskFullBar from "@/features/shell/macro/DiskFullBar.vue"
import LeftBehindBar from "@/features/shell/macro/LeftBehindBar.vue"
import NodeStoppedBar from "@/features/shell/macro/NodeStoppedBar.vue"
import ShortcutHelp from "@/features/shell/commands/ShortcutHelp.vue"
import ReplacedBar from "@/features/update/ReplacedBar.vue"
import UpdateBar from "@/features/update/UpdateBar.vue"
import EditorBar from "@/features/shell/macro/EditorBar.vue"
import UpdateProgress from "@/features/update/UpdateProgress.vue"
import ToastCenter from "@/features/attention/ToastCenter.vue"
import DeepLinkInstallDialog from "@/features/shell/macro/DeepLinkInstallDialog.vue"
import DesktopOpenHost from "@/features/shell/macro/DesktopOpenHost.vue"
import { budAsked } from "@/features/budding/asked"
import { lookAsked } from "@/features/looks/choose/asked"
import MacroShell from "@/features/shell/macro/MacroShell.vue"
import ResumeImagesDialog from "@/features/shell/resume/ResumeImagesDialog.vue"
import WorkspaceResumeDialog from "@/features/shell/resume/WorkspaceResumeDialog.vue"
import OverlayLayer from "@/ext/overlay/OverlayLayer.vue"
import { useDesktopPublisher } from "@/ext/host/work/desktopContext"
import { useWorkContext } from "@/ext/host/work/workContext"
import { useBuiltinCommands } from "@/features/shell/commands/useBuiltinCommands"
import { useWaitingPearls } from "@/features/canvas/waiting/useWaitingPearls"
import { useConnectIntent } from "@/features/accounts/hosts/useConnectIntent"
import { useDensity } from "@/platform/device/useDensity"
import { useShellKind } from "@/platform/device/useShellKind"
import { useDesktopCommands } from "@/features/shell/desktop/useDesktopCommands"
import { useDesktopMenu } from "@/features/shell/desktop/useDesktopMenu"
import { useKeepAwake } from "@/features/shell/desktop/useKeepAwake"
import { useSoftKeyboard } from "@/platform/device/useSoftKeyboard"
import { useWindowChrome } from "@/platform/desktop/useWindowChrome"
import { useDesktopTrayItems } from "@/features/shell/desktop/useDesktopTrayItems"
import { useDesktopTrayMenu } from "@/features/shell/desktop/useDesktopTrayMenu"
import { useDesktopPopout } from "@/features/shell/popout/useDesktopPopout"
import { useDesktopSummon } from "@/features/shell/desktop/useDesktopSummon"
import { useDocumentAttention } from "@/features/attention/store/useDocumentAttention"
import { useGivenStore } from "@/features/canvas/giving/given"
import { useGiven } from "@/features/shell/macro/useGiven"
import { useWaitingNotices } from "@/features/waiting/notices"
import { useBrowserLanguage } from "@/features/setup/browserLanguage"
import { useFollowSettings } from "@/features/settings/store/followSettings"
import { openSettingsSection } from "@/state/settings/settingsNav"
import { useAttentionEffects } from "@/features/attention/store/useAttentionEffects"
import { usePush } from "@/features/attention/push/usePush"
import { useKeyboardShortcuts } from "@/features/shell/commands/useKeyboardShortcuts"
import { useAccess } from "@/platform/hosts/useAccess"
import { useAuthStore } from "@/platform/hosts/auth"
import { useInstancesStore } from "@/state/sessions/instances"
import { useLocaleStore } from "@/platform/i18n/locale"
import { useThemeStore } from "@/platform/prefs/theme"
import { useTabsStore } from "@/state/tabs/tabs"
import { installPlaceLinks, openPlace } from "@/features/places/places"
import { installDeepLinks } from "@/features/shell/desktop/deepLink"
import { installExternalLinkGuard } from "@/platform/links/openLinks"
import { appHands } from "@/platform/device/phoneApp"
import { hasDesktopHost } from "@/platform/desktop/hostBridge"
import { inEditor } from "@/platform/desktop/vscode/editor"
import { lazyView, loadPart } from "@/platform/pageVersion/lazyView"

const BudDialog = lazyView(() => import("@/features/budding/BudDialog.vue"), { prefetch: false, beside: true, quiet: true })
const CreatureLook = lazyView(() => import("@/features/looks/choose/CreatureLook.vue"), { prefetch: false, beside: true, quiet: true })
const DeviceRequest = lazyView(() => import("@/features/settings/remote/DeviceRequest.vue"), { prefetch: false, early: true, beside: true, quiet: true })
const PagePointer = lazyView(() => import("@/features/pointing/PagePointer.vue"), { prefetch: false, early: true, beside: true, quiet: true })
const AtHand = lazyView(() => import("@/features/atHand/AtHand.vue"), { prefetch: false, beside: true, quiet: true })
const LostComputer = lazyView(() => import("@/features/accounts/hosts/places/LostComputer.vue"), { prefetch: false })
const HostsSheet = lazyView(() => import("@/features/accounts/hosts/HostsSheet.vue"))
const AdminTokenModal = lazyView(() => import("@/features/accounts/auth/AdminTokenModal.vue"))
const GiveDialog = lazyView(() => import("@/features/accounts/giving/GiveDialog.vue"), { prefetch: false })
const DesktopFirstRun = lazyView(() => import("@/features/shell/desktop/DesktopFirstRun.vue"), { prefetch: false })
const LoginPromptModal = lazyView(() => import("@/features/accounts/auth/LoginPromptModal.vue"))

// The place of the app that its address named when it was opened.
const props = defineProps({
  place: { type: Array, default: null },
  /** What the app of a phone wants first after it left a computer: `chosen`, or `list` and `add` of the places. */
  show: { type: String, default: "" },
})
// The app of a phone and what it has at hand for the page.
const atHand = appHands()
let firstPlace = props.place
function goToFirstPlace() {
  if (firstPlace) openPlace(firstPlace)
  firstPlace = null
}

useDesktopPublisher(
  () => useWorkContext({ local: true, retainLast: true, includeSpeech: true }),
  () => ["attach", "gem"].includes(useTabsStore().activeTab?.kind),
)
const openOverlaySettings = (event) => {
  const section = event.detail?.section
  if (section === "ext:virtual-pet/pets" || section === "overlays") openSettingsSection(section)
}
window.addEventListener("kt:overlay-settings", openOverlaySettings)
onBeforeUnmount(() => window.removeEventListener("kt:overlay-settings", openOverlaySettings))

const desktop = hasDesktopHost()
const framed = inEditor()
const theme = useThemeStore()
const locale = useLocaleStore()
const { isCompact } = useDensity()

theme.init()
locale.init()

// A phone and a desktop each keep a size of the whole page.
const { phoneSized } = useShellKind()
watch(phoneSized, (phone) => theme.setMobileMode(phone), { immediate: true })

const auth = useAuthStore()
watch(
  () => auth.ready,
  (ready) => ready && auth.openInvitation(),
  { immediate: true },
)

useAccess()
useGiven()
const given = useGivenStore()
useBrowserLanguage()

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
usePush()
useWaitingNotices()
useWaitingPearls()
useFollowSettings()
useBuiltinCommands()

// Host picker state — accessed by ``HostChip`` via a global
// event so we don't have to thread a prop through every shell
// component.  The chip dispatches ``kt-open-host-picker`` on click;
// ``detail.page`` names the page it opens on.  On the page of a computer the
// app of a phone takes the event and shows its own list (``PageBridge.java``).
const hostPickerOpen = ref(["list", "add"].includes(props.show))
const hostPage = ref(props.show === "add" ? "add" : "list")
useAppPlace()
if (props.show) choosePhone()
const tabs = useTabsStore()

function openHostPicker(event) {
  hostPage.value = event.detail?.page || "list"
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
  const uninstallPlaceLinks = installPlaceLinks()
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
    uninstallPlaceLinks()
  })
}
</script>
