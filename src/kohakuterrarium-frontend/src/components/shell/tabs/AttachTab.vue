<template>
  <div v-if="instance" class="h-full flex flex-col overflow-hidden">
    <SetupBar v-if="setupKind" :kind="setupKind" :instance="instance" />
    <div class="flex-1 min-h-0">
      <SessionShellV2 v-if="isV2" :instance="instance" :instance-id="target" :machine="machine" :session-name="sessionName" :refresh="loadInstance" :focused="isKeyboardTarget" @stop="confirmStop = true" />
      <CompactWorkspaceShell v-else-if="isCompact" :instance-id="target" />
      <WorkspaceShell v-else :instance-id="target" @stop="confirmStop = true" />
    </div>
    <ConfirmStopDialog v-if="confirmStop" :instance="instance" @close="confirmStop = false" @stopped="onStopped" />
  </div>
  <div v-else class="h-full flex flex-col">
    <TouchHeader v-if="isCompact && isV2" :root="alone" :title="tab.config_name || ''" @back="back" />
    <MachineNotice v-if="machine && !machine.silent" class="flex-1 min-h-0" :machine="machine" :session-id="target" :session-name="sessionName" :title="tab.config_name || ''" />
    <div v-else class="flex-1 flex flex-col items-center justify-center text-secondary text-sm gap-2">
      <span :class="waits ? 'i-carbon-circle-dash animate-spin' : 'i-carbon-warning-alt'" class="text-2xl text-warm-400" />
      <div>{{ t(waits ? "touch.session.loading" : "touch.session.gone") }}</div>
      <button v-if="!waits && savedRow" class="kt-tap-around text-sm text-iolite hover:underline" data-test="attach-resume" @click="resumeSaved">{{ t("common.resume") }}</button>
      <button v-else-if="!waits" class="kt-tap-around text-sm text-iolite hover:underline" @click="loadInstance">{{ t("common.retry") }}</button>
    </div>
  </div>
</template>

<script setup>
import { computed, onMounted, onUnmounted, provide, ref, watch, watchEffect } from "vue"
import { ElMessage } from "element-plus"

import { useSessionMachine } from "@/components/cluster/away/useSessionMachine"
import { useUiVersion } from "@/components/session-v2/model/useUiVersion"
import { followed, isDemo } from "@/components/setup/state"
import TouchHeader from "@/components/shell/touch/TouchHeader.vue"
import { loadSessionShell } from "@/components/shell/touch/lazyParts"
import ConfirmStopDialog from "@/components/shell/tabs/ConfirmStopDialog.vue"
import { useArtifactDetector } from "@/composables/useArtifactDetector"
import { useDensity } from "@/composables/useDensity"
import { provideScope } from "@/composables/useScope"
import { useTouchBack } from "@/nav/useTouchBack"
import { provideCodePin } from "@/public/chat/codePin"
import { useCanvasStore } from "@/stores/canvas"
import { useChatStore } from "@/stores/chat"
import { useClusterStore } from "@/stores/cluster"
import { useConversationsStore } from "@/stores/conversations"
import { useEditorStore } from "@/stores/editor"
import { useInstancesStore } from "@/stores/instances"
import { useLayoutStore } from "@/stores/layout"
import { DEFAULT_PRESET_ID } from "@/stores/layoutPanels"
import { useTabsStore } from "@/stores/tabs"
import { buildAttachPanelProps } from "@/utils/attachPanelProps"
import { useI18n } from "@/utils/i18n"
import { lazyView } from "@/utils/lazyView"
import { createChangePoller, sessionKind } from "@/utils/serverChanges/poller"

const MachineNotice = lazyView(() => import("@/components/cluster/away/MachineNotice.vue"), { prefetch: false })
const SessionShellV2 = lazyView(loadSessionShell, { prefetch: false })
const panels = { prefetch: () => !useUiVersion().isV2.value }
const WorkspaceShell = lazyView(() => import("@/components/layout/WorkspaceShell.vue"), panels)
const CompactWorkspaceShell = lazyView(() => import("@/components/shell/CompactWorkspaceShell.vue"), panels)
const SetupBar = lazyView(() => import("@/components/setup/lessons/SetupBar.vue"), { prefetch: false })

const props = defineProps({ tab: { type: Object, required: true } })

const target = computed(() => props.tab.target)
const instances = useInstancesStore()
const conversations = useConversationsStore()

// Provide the scope for every per-instance store before resolving any
// of them. ChatPanel + descendants will inject this scope and land on
// the per-attach Pinia store rather than the legacy singleton — so two
// attach tabs for two creatures of the same config (e.g. two
// ``general`` instances) don't share state, WS, or messages.
provideScope(target.value)

// Pass scope EXPLICITLY here. Vue 3's ``inject()`` does not see the
// caller's own ``provide()`` — it only walks ancestor provides. So
// ``useChatStore()`` (which would call ``injectScope()`` internally)
// would return the default singleton in this very component, while
// every descendant correctly resolves to the scoped store. The result
// would be ``initForInstance`` populating the default store while
// ChatPanel / StatusBar / AppHeader / ModelSwitcher read an empty
// scoped one. Passing the scope in by hand keeps writes and reads on
// the same store.
const chat = useChatStore(target.value)
const editor = useEditorStore(target.value)
const layout = useLayoutStore(target.value)
const tabsStore = useTabsStore()
const { isCompact } = useDensity()
const { isV2 } = useUiVersion()
const { back, alone } = useTouchBack()
const { t } = useI18n()

const isActiveAttachTab = computed(() => Object.values(tabsStore.tabGroups).some((group) => group.activeId === props.tab.id))
// The shown tab of the focused group takes the keyboard (Esc) when tabs are split.
const isKeyboardTarget = computed(() => {
  const focused = tabsStore.focusedGroup
  return focused ? focused.activeId === props.tab.id : isActiveAttachTab.value
})

// Per-scope artifact scanning. App.vue keeps its own (default-scope)
// detector for the v1 page-routed flow; this one feeds the scoped
// canvas store from the scoped chat store. Without it, image_url
// parts from agent-side image generation never reach the macro
// shell's Canvas panel because the global detector reads the empty
// default chat store. Pass active state so returning to this macro tab
// forces a catch-up scan for artifacts that arrived while hidden.
useArtifactDetector(target.value, { active: isActiveAttachTab })
provideCodePin((block) => useCanvasStore(target.value).pinBlock(block))

const loadedInstance = ref(null)
const loading = ref(true)
/** It is being loaded, or the tutorial has stopped it to bring it back. */
const waits = computed(() => loading.value || Boolean(followed.value?.returning && followed.value.id === target.value))
const gone = ref(false)
const confirmStop = ref(false)
let refreshTimer = null
let disposed = false

// Lenient instance lookup: a tab opened pre-upgrade was keyed by
// ``creature_id``, but after the graph grows past one member the
// canonical instance handle is the ``graph_id``. Match by either
// identity, or by membership in the graph's creature roster, so
// the tab keeps resolving to its session without forcing the user
// to re-open from the dashboard.
function _matchesInstance(inst, id) {
  if (!inst || !id) return false
  if (inst.id === id) return true
  if (inst.graph_id === id) return true
  return (inst.creatures || []).some((c) => c.creature_id === id || c.agent_id === id || c.name === id)
}

const { machine, sessionName, savedRow } = useSessionMachine(
  () => target.value,
  () => loadedInstance.value,
  () => gone.value,
)

const instance = computed(() => {
  const id = target.value
  if (!id) return null
  if (gone.value && machine.value) return loadedInstance.value
  if (_matchesInstance(loadedInstance.value, id)) return loadedInstance.value
  if (_matchesInstance(instances.current, id)) return instances.current
  return instances.list.find((it) => _matchesInstance(it, id)) || null
})

// Provide panelProps for the existing WorkspaceShell zones, mirroring
// pages/instances/[id].vue exactly (chat panel + status + files + …).
const panelProps = computed(() =>
  buildAttachPanelProps({
    instance: instance.value,
    onOpenTab: handleOpenTab,
    onSelectFile: (path) => editor.openFile(path),
  }),
)
provide("panelProps", panelProps)

// A practice session carries its lesson over it, the first session what waits for its answer.
const setupKind = computed(() => {
  const mine = followed.value && _matchesInstance(instance.value, followed.value.id)
  return mine ? followed.value.kind : isDemo(instance.value) ? "demo" : ""
})

async function loadInstance() {
  const id = target.value
  if (!id || disposed) return
  loading.value = true
  try {
    const loaded = await instances.fetchOne(id)
    if (disposed) return
    gone.value = !loaded
    if (!loaded) {
      const cluster = useClusterStore()
      if (cluster.isCluster) await cluster.refreshAway()
      // What was shown stays readable while the session's machine is away.
      if (!machine.value || !isV2.value) loadedInstance.value = null
      return
    }
    loadedInstance.value = loaded
    // Reset chat only when bound to a *truly different* instance
    // (e.g. the session viewer left ``chat._instanceId`` pointing at
    // ``session:<name>``, or the user opened a fresh tab for a
    // different session). Skip the reset when the bound id is just
    // a different handle for the same graph (creature_id ↔ graph_id
    // after a solo→multi upgrade) — otherwise every refresh would
    // wipe the chat state and yank the user out of their tab.
    const sameInstance = chat._instanceId === id || chat._instanceId === loaded.id || chat._instanceId === loaded.graph_id
    if (chat._instanceId && !sameInstance) {
      chat.resetForRouteSwitch()
    }
    // ``initialTab`` is only honoured on a *fresh* switch into this
    // chat instance. On remount (e.g. user toggles to the graph
    // editor tab and back) or on a refresh, ``chat._instanceId``
    // already matches and we pass null so the user's current sub-tab
    // selection is preserved instead of getting snapped back.
    const isFreshSwitch = !sameInstance
    const initialTab = isFreshSwitch ? props.tab.initialTab || null : null
    chat.initForInstance(loaded, { initialTab })
    applyPreset()
  } finally {
    loading.value = false
  }
}

/** Start the stopped session again where it ran last. */
async function resumeSaved() {
  loading.value = true
  try {
    await conversations.resume(savedRow.value)
    await loadInstance()
  } catch (err) {
    ElMessage.error(t("sessions.resumeFailed", { message: err?.response?.data?.detail || err?.message || String(err) }))
  } finally {
    loading.value = false
  }
}

function applyPreset() {
  const id = target.value
  if (!id) return
  layout.loadInstanceOverrides(id)
  const remembered = layout.getInstancePresetId(id)
  if (remembered && layout.allPresets[remembered]) {
    layout.switchPreset(remembered)
    return
  }
  // Every fresh tab lands on the default layout; the status rail carries
  // the creature list, so a multi-creature graph needs no other preset.
  layout.switchPreset(DEFAULT_PRESET_ID)
}

watch(
  () => layout.activePresetId,
  (id) => {
    const instId = target.value
    if (id && instId && !id.startsWith("legacy-")) {
      layout.rememberInstancePreset(instId, id)
    }
  },
)

function handleOpenTab(tabKey) {
  chat.openTab(tabKey)
}

watch(target, () => loadInstance())
// The machine is back, or another one has taken the session.
watch(
  () => Boolean(machine.value),
  (waits) => {
    if (!waits) loadInstance().catch((err) => console.error("Instance refresh failed:", err))
  },
)

function markVisibleConversationRead() {
  if (typeof document === "undefined") return
  if (!isActiveAttachTab.value || document.visibilityState === "hidden" || !document.hasFocus()) return
  for (const tab of chat.visibleTabs || []) chat.markAttentionRead(tab)
}

/** Messages may have been typed or taken back on another device meanwhile. */
function reviewWaiting() {
  if (chat.awayMachine && document.visibilityState !== "hidden") void chat._reviewWaiting()
}

watch([isActiveAttachTab, () => chat.activeTab, () => chat.secondTab, () => chat.secondTabShown], markVisibleConversationRead, { immediate: true })
watchEffect(() => {
  if ((chat.visibleTabs || []).some((tab) => chat.attentionByTab[tab]?.completed > 0)) markVisibleConversationRead()
})

onMounted(async () => {
  window.addEventListener("focus", markVisibleConversationRead)
  document.addEventListener("visibilitychange", markVisibleConversationRead)
  document.addEventListener("visibilitychange", reviewWaiting)
  await loadInstance()
  if (disposed) return
  refreshTimer = createChangePoller(
    () => sessionKind(target.value),
    () =>
      loadInstance().catch((err) => {
        console.error("Instance refresh failed:", err)
        return false
      }),
    5000,
  )
  refreshTimer.start()
})

onUnmounted(() => {
  disposed = true
  window.removeEventListener("focus", markVisibleConversationRead)
  document.removeEventListener("visibilitychange", markVisibleConversationRead)
  document.removeEventListener("visibilitychange", reviewWaiting)
  if (refreshTimer) {
    refreshTimer.stop()
    refreshTimer = null
  }
})

async function onStopped() {
  confirmStop.value = false
  // Close the attach + inspector tabs for this target.
  await tabsStore.detach(target.value)
}
</script>
