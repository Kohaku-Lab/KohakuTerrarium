<template>
  <TouchSession v-if="isCompact" :machine="machine" :session-name="sessionName" :view="view" @stop="$emit('stop')" />
  <div v-else ref="rootEl" class="kt-v2 kt-v2-canvas h-full flex flex-col overflow-hidden" data-test="session-v2">
    <div v-if="!creature" class="kt-pane shrink-0" data-region><SessionBar @stop="$emit('stop')" /></div>
    <ViewChangeLine v-if="view" :view="view" />
    <MachineNotice v-if="machine" strip :machine="machine" :session-name="sessionName" />
    <SplitNotice />
    <StandingNotes />
    <ConfigNotes />
    <div class="flex-1 min-h-0 relative overflow-hidden" data-region>
      <KeepAlive :include="kept">
        <component :is="current" :key="ctx.tab.value" class="absolute inset-0" />
      </KeepAlive>
    </div>
  </div>
</template>

<script setup>
import { computed, provide, ref, toRef, watch } from "vue"

import MachineNotice from "@/features/cluster/away/MachineNotice.vue"
import { useClusterStore } from "@/state/machines/cluster"
import { provideBecomeTwo } from "@/features/budding/becomeTwo"
import { provideContinueApart } from "@/features/history/viewer/useContinueApart"
import SessionBar from "@/features/session/bar/SessionBar.vue"
import ConfigNotes from "@/features/session/ConfigNotes.vue"
import SplitNotice from "@/features/session/SplitNotice.vue"
import StandingNotes from "@/features/session/StandingNotes.vue"
import ChatTab from "@/features/session/chat/columns/ChatTab.vue"
import { provideSessionCanvas } from "@/features/session/model/canvas/sessionCanvas"
import { provideSessionQuestions } from "@/features/session/model/questions"
import { TABS } from "@/features/session/model/registry"
import { useEditorLink } from "@/features/session/model/editor/useEditorLink"
import { createSessionV2, provideSessionV2 } from "@/features/session/model/sessionContext"
import { useSessionView } from "@/features/session/model/sessionView"
import { awayInstance } from "@/state/sessions/members/creatures"
import { useSessionCommands } from "@/features/session/model/useSessionCommands"
import { useRoomCounts } from "@/features/chat/room/useRoomCounts"
import ViewChangeLine from "@/features/chat/widgets/view/ViewChangeLine.vue"
import { useUnseenWork } from "@/features/session/model/useUnseenWork"
import { useConversationsStore } from "@/state/sessions/conversations"
import { firstMessageOf } from "@/state/newSession/firstMessage"
import { TouchSession } from "@/features/session/lazyTouch"
import { tabKeyFor } from "@/state/sessions/members/creatureKeys"
import { useTabsStore } from "@/state/tabs/tabs"
import { useDensity } from "@/platform/device/useDensity"
import { useChatStore } from "@/features/chat/store/chat"

/**
 * The v2 session tab: the session bar over one whole-page tab (Chat,
 * Graph, Status, Workspace, Debug, Settings), or on a phone the touch
 * session. Provides the session context and the scoped chat store the
 * reused chat components inject. With `creature`, the id of one, it is the conversation with
 * that one alone, for a page about it: no bar, no list of creatures and channels, and what
 * else a session has opens in its own tab.
 */
const props = defineProps({
  instance: { type: Object, required: true },
  instanceId: { type: String, required: true },
  // The machine the session waits for ({nodeId, since, silent}), or null when it is there.
  machine: { type: Object, default: null },
  sessionName: { type: String, default: "" },
  // Reloads the instance this shell shows (and the chat store's view of it).
  refresh: { type: Function, default: null },
  // Whether this shell takes keyboard shortcuts (false for a session shown in an unfocused split group).
  focused: { type: Boolean, default: true },
  creature: { type: String, default: "" },
})
const emit = defineEmits(["stop"])

// Chat and Workspace both host a chat column, so Chat stays cached only while Workspace is not shown.
const ALWAYS_KEPT = ["StatusTab", "DebugTab", "SettingsTab"]
const { isCompact, columns, byFinger } = useDensity()
const chat = useChatStore()
provide("chatStore", chat)
const tabs = useTabsStore()
const sole = computed(() => {
  const one = props.creature && props.instance?.creatures?.find(({ creature_id: id }) => id === props.creature)
  return one ? tabKeyFor(one.name, chat._rootSourceName) : ""
})
/** Open what a page about one creature has no room for in the tab of the session. */
function elsewhere(way, args) {
  const [initialTab] = way === "showConversation" ? args : [sole.value]
  void tabs.openSurface(props.instanceId, "chat", { whole: true, initialTab, then: way === "showConversation" ? null : { way, args } })
}
const ctx = provideSessionV2(
  createSessionV2({
    instance: computed(() => (props.machine && !props.machine.silent ? awayInstance(props.instance, props.machine) : props.instance)),
    instanceId: toRef(props, "instanceId"),
    chat,
    focused: toRef(props, "focused"),
    refresh: () => props.refresh?.(),
    phone: isCompact,
    stop: () => emit("stop"),
    sole,
    elsewhere: props.creature ? elsewhere : null,
  }),
)
const conversations = useConversationsStore()
const cluster = useClusterStore()
// A copy goes on where the first is.
provideContinueApart(() => {
  const row = conversations.rows.find((one) => one.runtime_id === props.instanceId)
  if (!row) return ""
  const nodes = (props.instance?.creatures || []).map((one) => one.home_node || row.node_id)
  if (![row.node_id, ...nodes].every(cluster.isThere)) return ""
  return row.saved_name || (!row.node_id || row.node_id === "_host" ? "" : row.runtime_id)
})
provideBecomeTwo(ctx)
provideSessionQuestions(ctx, provideSessionCanvas(ctx, { phone: isCompact }))
useUnseenWork(ctx)
useRoomCounts(ctx)
useEditorLink(ctx)
// One press leads to the page of a creature, and the next key writes to it.
if (props.creature && !byFinger.value)
  watch(
    () => chat._instanceId && sole.value && ctx.column.actions.value,
    (actions, _, done) => {
      if (!actions || !props.focused) return
      const frame = requestAnimationFrame(() => actions.focus())
      done(() => cancelAnimationFrame(frame))
    },
    { immediate: true, flush: "post" },
  )
const rootEl = ref(null)
const view = useSessionView(ctx, { width: () => rootEl.value?.clientWidth || 0 })
useSessionCommands(ctx, { phone: computed(() => isCompact.value && columns.value === 1), touch: isCompact, keys: () => !byFinger.value && (!isCompact.value || columns.value === 2) })

// "Open chat" leads to the chat, whatever page of the session is open.
watch(
  () => tabs.wantedChats[props.instanceId],
  (wanted) => {
    if (!wanted || !!wanted.home !== !!props.creature) return
    const { conversation, then } = tabs.takeWantedChat(props.instanceId)
    ctx.setTab("chat")
    // A chat that is not loaded yet begins with the conversation its tab names.
    if (conversation && chat._instanceId) chat.openTab(conversation)
    // What was picked in a chat elsewhere, such as the screen a creature works at.
    const shown = then?.way === "openWidget" && ctx.widget.value === then.args[0]
    if (then && !shown) ctx[then.way](...then.args)
  },
  { immediate: true },
)

// A conversation opened from elsewhere is shown where conversations are.
watch(
  () => chat.landing,
  (landing) => landing && !["chat", "workspace"].includes(ctx.tab.value) && ctx.setTab("chat"),
  { immediate: true },
)

// A message left for this session is sent, and answered, in its chat.
watch(
  () => firstMessageOf(chat),
  (id) => id && ctx.setTab("chat"),
  { immediate: true },
)

const current = computed(() => (ctx.tab.value === "chat" ? ChatTab : TABS[ctx.tab.value]))
const kept = computed(() => (ctx.tab.value === "workspace" ? ALWAYS_KEPT : ["ChatTab", ...ALWAYS_KEPT]))
</script>
