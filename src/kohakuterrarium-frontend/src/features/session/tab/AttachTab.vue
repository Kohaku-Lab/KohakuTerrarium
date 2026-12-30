<template>
  <div v-if="instance" class="h-full flex flex-col overflow-hidden">
    <SetupBar v-if="setupKind && !creature" :kind="setupKind" :instance="instance" />
    <div class="flex-1 min-h-0">
      <SessionShellV2 :instance="instance" :instance-id="target" :machine="machine" :session-name="sessionName" :refresh="loadInstance" :focused="isKeyboardTarget" :creature="creature" @stop="confirmStop = true" />
    </div>
    <ConfirmStopDialog v-if="confirmStop" :instance="instance" @close="confirmStop = false" @stopped="onStopped" />
  </div>
  <div v-else class="h-full flex flex-col">
    <TouchHeader v-if="isCompact && !creature" :root="alone" :title="title" @back="back" />
    <MachineNotice v-if="machine && !machine.silent" class="flex-1 min-h-0" :machine="machine" :session-id="target" :session-name="sessionName" :title="title" />
    <div v-else class="flex-1 flex flex-col items-center justify-center text-secondary kt-text-body gap-2">
      <span :class="waits || converts ? 'i-carbon-circle-dash animate-spin' : 'i-carbon-warning-alt'" class="text-2xl text-warm-400" />
      <div v-if="converts" data-test="attach-converting">{{ t("sessions.resumePhase.converting") }} {{ converts.percent }}%</div>
      <div v-else>{{ t(waits ? "touch.session.loading" : removed ? "machine.removed" : unsaved ? "touch.session.unsaved" : "touch.session.gone") }}</div>
      <template v-if="waits || converts || removed || unsaved" />
      <button v-else-if="savedRow" class="kt-tap-around kt-text-body text-iolite hover:underline" data-test="attach-resume" @click="resumeSaved">{{ t("common.resume") }}</button>
      <button v-else class="kt-tap-around kt-text-body text-iolite hover:underline" data-test="attach-retry" @click="retry">{{ t("common.retry") }}</button>
    </div>
  </div>
</template>

<script setup>
import { computed, onMounted, onUnmounted, ref, watch, watchEffect } from "vue"
import { ElMessage } from "element-plus"

import { useSessionMachine } from "@/features/cluster/away/useSessionMachine"
import { forgetSaved } from "@/features/history/list/deletion/forgetSaved"
import { followed, isDemo } from "@/state/setup/state"
import TouchHeader from "@/features/phone/TouchHeader.vue"
import { loadSessionShell } from "@/features/session/loadShell"
import ConfirmStopDialog from "@/features/session/tab/ConfirmStopDialog.vue"
import { followJoined } from "@/features/session/tab/followJoined"
import { useArtifactDetector } from "@/features/session/model/canvas/useArtifactDetector"
import { useDensity } from "@/platform/device/useDensity"
import { getRuntimeScope } from "@/platform/scope/runtimeScope"
import { provideScope } from "@/platform/scope/useScope"
import { useTouchBack } from "@/features/phone/useTouchBack"
import { provideCodePin } from "@/features/markdown/code/codePin"
import { useCanvasStore } from "@/features/canvas/store/canvas"
import { useChatStore } from "@/features/chat/store/chat"
import { useClusterStore } from "@/state/machines/cluster"
import { tellNotResumed } from "@/state/resume/notResumed"
import { useConversationsStore } from "@/state/sessions/conversations"
import { useInstancesStore } from "@/state/sessions/instances"
import { useConvertingStore } from "@/state/sessions/saved/converting"
import { useSessionTitle } from "@/state/sessions/names/useSessionTitle"
import { useTabsStore } from "@/state/tabs/tabs"
import { sessionAPI } from "@/platform/api/api"
import { useAuthStore } from "@/platform/hosts/auth"
import { useI18n } from "@/platform/i18n/i18n"
import { lazyView } from "@/platform/pageVersion/lazyView"
import { createChangePoller, sessionKind } from "@/platform/ws/serverChanges/poller"
import { followKinds, useServerChanged } from "@/platform/ws/serverChanges/useServerChanged"

const MachineNotice = lazyView(() => import("@/features/cluster/away/MachineNotice.vue"), { prefetch: false })
const SessionShellV2 = lazyView(loadSessionShell, { prefetch: false })
const SetupBar = lazyView(() => import("@/features/setup/lessons/SetupBar.vue"), { prefetch: false })

/**
 * The tab of a session: loads it, follows it to another id or machine, and says so when it is
 * not there. A page about the one `creature` of it draws its own header and finds the session.
 */
const props = defineProps({ tab: { type: Object, required: true }, creature: { type: String, default: "" } })

const target = computed(() => props.tab.target)
const instances = useInstancesStore()
const conversations = useConversationsStore()

// Provide the scope for every per-instance store before resolving any
// of them. The chat and its descendants inject this scope and land on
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
// the session read an empty scoped one. Passing the scope in by hand keeps writes and reads on
// the same store.
const chat = useChatStore(target.value)
const tabsStore = useTabsStore()
const { isCompact } = useDensity()
const { back, alone } = useTouchBack()
const { name: title } = useSessionTitle({ target: () => target.value, given: () => [props.tab.config_name] })
const { t } = useI18n()

const isActiveAttachTab = computed(() => Object.values(tabsStore.tabGroups).some((group) => group.activeId === props.tab.id))
// The shown tab of the focused group takes the keyboard (Esc) when tabs are split.
const isKeyboardTarget = computed(() => {
  const focused = tabsStore.focusedGroup
  return focused ? focused.activeId === props.tab.id : isActiveAttachTab.value
})

// Feeds the scoped canvas store from the scoped chat store. Pass active state so returning to this macro tab
// forces a catch-up scan for artifacts that arrived while hidden.
useArtifactDetector(target.value, { active: isActiveAttachTab })
provideCodePin((block) => useCanvasStore(target.value).pinBlock(block))

const loadedInstance = ref(null)
const loading = ref(true)
/** It is being loaded, or the tutorial has stopped it to bring it back. */
const waits = computed(() => loading.value || Boolean(followed.value?.returning && followed.value.id === target.value))
const gone = ref(false)
/** Whether nothing is saved of it any more; null until the server was asked. */
const unsaved = ref(null)
// The host and login the session was there with since this tab opened, "" before.
let thereWith = ""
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

// The name the session is saved by, "" until a list has told it: its id is that of the run.
const listed = ref("")
const savedAs = computed(() => props.tab.saved_name || listed.value)
const { machine, removed, sessionName, savedRow } = useSessionMachine(
  () => target.value,
  () => loadedInstance.value,
  () => gone.value,
  () => savedAs.value,
)
const converts = computed(() => useConvertingStore().of(savedAs.value || sessionName.value))
const nameInList = computed(() => {
  const running = conversations.liveRows.find((row) => row.runtime_id === target.value)
  return running?.saved_name || (savedRow.value ? savedAs.value || sessionName.value : "")
})
watch(
  [target, nameInList],
  ([id, name], [before] = []) => {
    if (name || id !== before) listed.value = name
    if (name) tabsStore.updateSurfaceMeta(id, { saved_name: name })
  },
  { immediate: true },
)

const instance = computed(() => {
  const id = target.value
  if (!id) return null
  if (gone.value && machine.value) return loadedInstance.value
  if (_matchesInstance(loadedInstance.value, id)) return loadedInstance.value
  if (_matchesInstance(instances.current, id)) return instances.current
  return instances.list.find((it) => _matchesInstance(it, id)) || null
})

// A practice session carries its lesson over it, the first session what waits for its answer.
const setupKind = computed(() => {
  const mine = followed.value && _matchesInstance(instance.value, followed.value.id)
  return mine ? followed.value.kind : isDemo(instance.value) ? "demo" : ""
})

async function loadInstance() {
  const id = target.value
  if (!id || disposed) return
  loading.value = true
  const asked = getRuntimeScope()
  try {
    const loaded = await instances.fetchOne(id)
    if (disposed) return
    gone.value = !loaded
    if (!loaded) {
      const cluster = useClusterStore()
      if (cluster.isCluster) await cluster.refreshAway()
      // What was shown stays readable while the session's machine is away.
      if (!machine.value) loadedInstance.value = null
      else if (!machine.value.silent && !loadedInstance.value) await showAsKnownLast(id)
      if (!machine.value && unsaved.value === null && !props.creature) await lookForSaved()
      return
    }
    unsaved.value = null
    foundWith(asked)
    if (loaded.id !== id && !_matchesInstance(loaded, id)) {
      if (!props.creature) followJoined(props.tab, loadedInstance.value, loaded)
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
  } finally {
    loading.value = false
  }
}

/** Show a session opened while its machine is away: what this server has of it can be read. */
async function showAsKnownLast(id) {
  const known = await instances.peekAway(id)
  if (disposed || !known || !gone.value || !machine.value) return
  loadedInstance.value = known
  chat.initForInstance(known, { initialTab: props.tab.initialTab || null })
}

/** Remember the login that found the session, unless another one came while it was `asked`. */
function foundWith(asked) {
  if (asked === getRuntimeScope()) thereWith = asked
}

/** Whether something is saved under `name`; null when the server does not tell. */
async function isSaved(name) {
  const asked = getRuntimeScope()
  try {
    await sessionAPI.describeDeletion(name)
    foundWith(asked)
    return true
  } catch (err) {
    return err?.response?.status === 404 ? false : null
  }
}

/**
 * Ask whether anything is saved of a session that does not run; one deleted elsewhere takes its
 * tab and what was typed there along. Under an unknown name nothing can be said of it.
 */
async function lookForSaved() {
  const name = savedAs.value
  if (!name) return
  const called = title.value || props.tab.config_name
  let saved = await isSaved(name)
  if (saved === false) {
    // A server that knows this login no more says the same.
    await useAuthStore().check()
    const same = !thereWith || thereWith === getRuntimeScope()
    saved = same ? await isSaved(name) : null
  }
  const nothing = saved === null ? null : !saved
  if (disposed || !gone.value) return
  unsaved.value = nothing
  const wasHere = thereWith === getRuntimeScope() && !removed.value
  if (nothing && wasHere && (await forgetSaved([name]))) ElMessage.info(t("sessions.deletedNamed", { name: called }))
}
useServerChanged(["saved_sessions"], () => gone.value && !machine.value && !loading.value && !props.creature && lookForSaved())

function retry() {
  unsaved.value = null
  return loadInstance()
}

/** Start the stopped session again where it ran last. */
async function resumeSaved() {
  loading.value = true
  try {
    const id = await conversations.resume(savedRow.value)
    const loaded = id && id !== target.value ? await instances.fetchOne(id) : null
    if (loaded && !_matchesInstance(loaded, target.value)) followJoined(props.tab, null, loaded)
    else await loadInstance()
  } catch (err) {
    tellNotResumed(t, err)
  } finally {
    loading.value = false
  }
}

watch(target, () => retry())
// A session that is deleted leaves the list of open ones.
watch(savedRow, (now, before) => {
  if (gone.value && before && !now) void retry()
})
// The machine is back, another one has taken the session, or it is known only now that it left.
watch(
  () => Boolean(machine.value),
  (waits) => {
    if (!waits || (gone.value && !loadedInstance.value)) loadInstance().catch((err) => console.error("Instance refresh failed:", err))
  },
)

function markVisibleConversationRead() {
  if (typeof document === "undefined") return
  if (!isActiveAttachTab.value || document.visibilityState === "hidden" || !document.hasFocus()) return
  for (const tab of chat.visibleTabs || []) chat.markAttentionRead(tab)
}

// Messages and answers for a machine that is away may be given or taken back on another device.
let stopHeld = null
watch(
  () => Boolean(chat.awayMachine || Object.keys(chat.awayByTab).length),
  (away) => {
    stopHeld?.()
    stopHeld = away ? followKinds(["held"], () => void chat._reviewWaiting()) : null
  },
  { immediate: true },
)

watch([isActiveAttachTab, () => chat.activeTab, () => chat.secondTab, () => chat.secondTabShown], markVisibleConversationRead, { immediate: true })
watchEffect(() => {
  if ((chat.visibleTabs || []).some((tab) => chat.attentionByTab[tab]?.completed > 0)) markVisibleConversationRead()
})

onMounted(async () => {
  window.addEventListener("focus", markVisibleConversationRead)
  document.addEventListener("visibilitychange", markVisibleConversationRead)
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
  stopHeld?.()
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
