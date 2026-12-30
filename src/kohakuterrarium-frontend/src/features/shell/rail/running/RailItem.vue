<template>
  <div :draggable="!editingName" class="rail-item group flex items-center gap-2 [@media(pointer:coarse)]:gap-x-1.5 px-3 py-1.5 [@media(pointer:coarse)]:py-0.5 [@media(pointer:coarse)]:min-h-11 hover:bg-warm-300/50 dark:hover:bg-warm-700/50 cursor-pointer" :class="{ 'opacity-70': resuming }" @click="onRowClick" @contextmenu.prevent="openMenu(contextMenuAnchor($event))">
    <!-- What it does now -->
    <LookPair v-if="faces.length" :creatures="faces" class="[--look-under:var(--kt-shell-rail)] dark:[--look-under:#272421]"
      ><span class="flex kt-text-micro"><CreatureMark :state="mark" aria-hidden="true" :data-test="instance.is_live ? 'project-session-running' : undefined" /></span
    ></LookPair>
    <span v-else class="w-3 h-3 -mx-0.5 shrink-0 flex items-center justify-center kt-text-caption"><CreatureMark :state="mark" aria-hidden="true" :data-test="instance.is_live ? 'project-session-running' : undefined" /></span>

    <div class="flex-1 min-w-0">
      <button type="button" class="block w-full min-w-0 text-left disabled:cursor-wait" :title="shownName" :disabled="resuming" @click.stop="onRowClick">
        <InlineName :defer-click="!instance.is_live" class="block kt-text-body truncate text-warm-800 dark:text-warm-200" :value="shownName" :disabled="!sessionTitle.canRename.value" :rename="sessionTitle.rename" @activate="onRowClick" @editing="editingName = $event" />
        <span v-if="resuming || converts" class="block truncate kt-text-micro text-warm-600 dark:text-warm-300" data-test="rail-resuming">{{ converts ? `${t("sessions.resumePhase.converting")} ${converts.percent}%` : resumeLabel(t, instance.saved_name) }}</span>
        <!-- One line: the time wraps out of it when the state needs the room. -->
        <span v-if="turnState && !asks.length" class="flex flex-wrap gap-x-2 h-[1lh] overflow-hidden kt-text-micro" :class="statusColor" data-test="rail-turn">
          <span class="max-w-full truncate" :title="turnState === 'outage' ? t('outage.state') : undefined">{{ partAway || (turnState === "idle" && rested ? rested : t(statusKey)) }}</span>
          <span v-if="elapsed" class="shrink-0 tabular-nums" data-test="rail-turn-elapsed">{{ elapsed }}</span>
          <span v-else-if="rested && (partAway || turnState !== 'idle')" class="shrink-0 text-warm-500" data-test="rail-turn-ended">{{ rested }}</span>
        </span>
        <span v-if="lastKnown.length" class="block truncate kt-text-micro text-warm-500" :title="lastKnownHint" data-test="rail-last-known">{{ t("machine.lastKnown") }}</span>
        <span v-if="away" class="block truncate kt-text-micro text-warm-500" :title="awaySentence(away)" data-test="rail-away">{{ sessionLine(useClusterStore().stoppingOf(instance.saved_name), away) }}</span>
      </button>
      <WaitingLine :asks="asks" :marked="mark === 'waiting'" :name="shownName" class="w-full kt-text-micro" @pick="waiting.show" />
    </div>

    <span v-if="marked?.pinned" class="i-carbon-pin-filled shrink-0 kt-text-micro text-warm-500" role="img" :aria-label="t('marks.pinned')" data-test="session-pinned" />
    <span v-if="instance.pwd_change_pending" class="shrink-0 kt-text-micro text-amber-shadow dark:text-amber-light" data-test="project-move-pending">{{ t("projectDrag.pendingBadge") }}</span>

    <!-- Surface indicators — Chat / Inspector -->
    <button class="rail-item__surface w-5 h-5 flex items-center justify-center rounded kt-text-caption shrink-0 disabled:cursor-wait" :disabled="resuming" :class="chatOpen ? 'bg-iolite text-white' : 'text-warm-400 hover:text-warm-700 hover:bg-warm-300 dark:hover:bg-warm-700'" :title="chatOpen ? t('shell.rail.closeChat') : t('shell.rail.openChat')" :aria-label="chatOpen ? t('shell.rail.closeChat') : t('shell.rail.openChat')" @click.stop="toggleChat"><span class="i-carbon-chat" /></button>
    <button class="rail-item__surface w-5 h-5 flex items-center justify-center rounded kt-text-caption shrink-0 disabled:cursor-wait" :disabled="resuming" :class="inspectorOpen ? 'bg-iolite text-white' : 'text-warm-400 hover:text-warm-700 hover:bg-warm-300 dark:hover:bg-warm-700'" :title="inspectorOpen ? t('shell.rail.closeInspector') : t('shell.rail.openInspector')" :aria-label="inspectorOpen ? t('shell.rail.closeInspector') : t('shell.rail.openInspector')" @click.stop="toggleInspector"><span class="i-carbon-radar" /></button>

    <button type="button" class="[@media(pointer:coarse)]:-ml-1.5 [@media(pointer:coarse)]:-mr-3 w-5 h-5 flex items-center justify-center shrink-0 rounded text-warm-500 hover:bg-warm-300 dark:hover:bg-warm-700" :title="t('lab.rail.turn.actions')" data-test="rail-session-more" @click.stop="openMenu(buttonMenuAnchor($event))"><span class="i-carbon-overflow-menu-horizontal" /></button>

    <Teleport to="body">
      <RailContextMenu v-if="menuPosition" :name="shownName" :position="menuPosition" :instance="instance" :chat-open="chatOpen" :inspector-open="inspectorOpen" @close="menuPosition = null" @toggle-chat="toggleChat" @toggle-inspector="toggleInspector" @detach="onDetach" :marks="marked" @end="endConversation" @leave="keepOf" @mark="setMark" />
    </Teleport>
  </div>
</template>

<script setup>
import { useConvertingStore } from "@/state/sessions/saved/converting"
import { resumeLabel } from "@/platform/api/resumeProgress"
import { computed, ref } from "vue"
import { ElMessage } from "element-plus"

import { ElMessageBox } from "@/design/dialog/questions"
import CreatureMark from "@/design/marks/CreatureMark.vue"
import { useMachineTexts } from "@/state/machines/useMachineTexts"
import { useWaitingToast } from "@/features/cluster/away/useWaitingToast"
import { MARKS } from "@/features/history/list/markEntries"
import { whenLabel } from "@/state/sessions/saved/historyRows"
import { allStopped } from "@/state/sessions/members/creatures"
import InlineName from "@/design/InlineName.vue"
import RailContextMenu from "@/features/shell/rail/running/RailContextMenu.vue"
import LookPair from "@/features/looks/figure/LookPair.vue"
import { facesShown } from "@/features/looks/store/shown"
import WaitingLine from "@/features/waiting/WaitingLine.vue"
import { railMenuItems } from "@/features/shell/rail/running/railMenu"
import { popOutInstance } from "@/features/shell/popout/useDesktopPopout"
import { buttonMenuAnchor, contextMenuAnchor } from "@/design/menu/useFloatingMenu"
import { runActionMenuId } from "@/ext/kinds/actions/actions"
import { useRailTurn } from "@/features/shell/rail/running/useRailTurn"
import { useLeaving } from "@/features/studio/app/useOpenStudio"
import { useWaiting } from "@/features/waiting/useWaiting"
import { asksOf } from "@/state/waiting/asks"
import { useClusterStore } from "@/state/machines/cluster"
import { someoneWorks } from "@/features/graph/model/working"
import { tellNotResumed } from "@/state/resume/notResumed"
import { useConversationsStore } from "@/state/sessions/conversations"
import { namesOf, useSessionMarksStore } from "@/state/sessions/saved/sessionMarks"
import { useSessionTitle } from "@/state/sessions/names/useSessionTitle"
import { useTabsStore } from "@/state/tabs/tabs"
import { popoutWindowsSupported } from "@/platform/desktop/hostBridge"
import { useI18n } from "@/platform/i18n/i18n"
import { nativeMenuSupported, showNativeMenu } from "@/platform/desktop/nativeMenu"

const props = defineProps({ instance: { type: Object, required: true }, label: { type: String, default: "" }, session: { type: Object, default: null } })
const tabs = useTabsStore()
const conversations = useConversationsStore()
const { t } = useI18n()
const menuPosition = ref(null)
const editingName = ref(false)
const sessionTitle = useSessionTitle({ savedName: () => props.instance.saved_name, given: () => [props.label, props.instance.config_name] })

const { awaySentence, sessionLine } = useMachineTexts()
const away = computed(() => useClusterStore().waitsFor(props.instance))
// One that this computer still brings back is opened as a saved one.
const awayElsewhere = computed(() => Boolean(away.value) && away.value.nodeId !== "_host")
const runtimeTarget = computed(() => (props.instance.is_live ? props.instance.runtime_id : awayElsewhere.value ? props.instance.saved_name : null))
const surfaces = computed(() => (runtimeTarget.value ? tabs.surfaceTabsForTarget(runtimeTarget.value) : {}))
const chatOpen = computed(() => Boolean(surfaces.value.chat))
const inspectorOpen = computed(() => Boolean(surfaces.value.inspector))
const resuming = computed(() => conversations.isResuming(props.instance.conversation_id || props.instance.id))

const converts = computed(() => (props.instance.is_live ? null : useConvertingStore().of(props.instance.saved_name)))

const { state: turnState, elapsed, restsSince } = useRailTurn(() => props.instance)
const rested = computed(() => whenLabel(restsSince.value, t))
const shownName = sessionTitle.name
const marks = useSessionMarksStore()
const savedName = computed(() => props.session?.name || props.instance.saved_name)
const marked = computed(() => (savedName.value ? { pinned: marks.isPinned(savedName.value), hidden: marks.isHidden(savedName.value), live: props.instance.is_live } : null))
const waiting = useWaiting()
const asks = computed(() => (runtimeTarget.value ? asksOf(waiting.items.value, runtimeTarget.value) : []))
const faces = computed(() => (facesShown.value ? (props.instance.creatures || []).filter((one) => one.look) : []))
const MARKS_OF_TURNS = { running: "processing", waiting: "waiting", outage: "outage", failed: "error" }
/** The state its mark shows: what its turn does, else idle. */
const mark = computed(() => {
  if (!props.instance.is_live || allStopped(props.instance)) return "stopped"
  if (props.instance.status === "errored") return "error"
  return MARKS_OF_TURNS[turnState.value] || "idle"
})
/** Of a team that rests here while a part of it is away: which machines, as nobody knows whether that part rests. */
const partAway = computed(() => {
  const machines = props.instance.parts_away || []
  return machines.length && ["idle", "completed"].includes(turnState.value) ? t("lab.history.status.awayOn", { machine: machines.join(", ") }) : ""
})
/** The machines of it that say nothing now: the row tells what they said last. */
const lastKnown = computed(() => props.instance.last_known || [])
const lastKnownHint = computed(() => lastKnown.value.map((machine) => t("machine.silent", { machine })).join(" "))
const statusKey = computed(() => (turnState.value === "outage" ? "outage.waiting" : `lab.rail.turn.${turnState.value}`))
const statusColor = computed(
  () =>
    (!partAway.value &&
      {
        running: "text-sapphire-shadow dark:text-sapphire-light",
        waiting: "text-amber-shadow dark:text-amber",
        outage: "text-amber-shadow dark:text-amber",
        completed: "text-sage-ink",
        stopped: "text-amber-shadow dark:text-amber",
        failed: "text-coral-shadow dark:text-coral",
      }[turnState.value]) ||
    "text-warm-500",
)

function setMark(id) {
  void marks.mark(namesOf(savedName.value, props.session?.parts), MARKS[id])
}

function runMenuChoice(id) {
  if (MARKS[id]) return setMark(id)
  switch (id) {
    case "toggle-chat":
      return void toggleChat()
    case "toggle-inspector":
      return void toggleInspector()
    case "open-in-window":
      return void popOutInstance(props.instance)
    case "detach":
      return onDetach()
    case "end":
      return void endConversation()
    case "make-creature":
    case "save-team":
      return void keepOf(id)
    default:
      return void runActionMenuId(id, { id: props.instance.id ?? "", name: props.instance.config_name || "" })
  }
}

const { saveTeam, makeCreature } = useLeaving()

function keepOf(id) {
  const { runtime_id: session, creatures } = props.instance
  return id === "save-team" ? saveTeam(session) : makeCreature(session, creatures[0].creature_id)
}

async function openMenu(position) {
  if (nativeMenuSupported()) {
    const items = railMenuItems({
      instance: props.instance,
      chatOpen: chatOpen.value,
      inspectorOpen: inspectorOpen.value,
      canPopOut: popoutWindowsSupported(),
      marks: marked.value,
      t,
    })
    if (await showNativeMenu(items, runMenuChoice)) return
  }
  menuPosition.value = position
}

async function onRowClick() {
  if (resuming.value) return
  // Activate the most-recently-active surface tab if any open;
  // else open chat as the default landing.
  const lastSurface = surfaces.value.chat?.id ?? surfaces.value.inspector?.id
  if (lastSurface) tabs.activateTab(lastSurface)
  else await toggleChat()
}

async function toggleChat() {
  if (resuming.value) return
  if (chatOpen.value) tabs.closeSurface(runtimeTarget.value, "chat")
  else await openSurface("chat")
}

async function toggleInspector() {
  if (resuming.value) return
  if (inspectorOpen.value) tabs.closeSurface(runtimeTarget.value, "inspector")
  else await openSurface("inspector")
}

async function openSurface(surface) {
  try {
    if (runtimeTarget.value) {
      await tabs.openSurface(runtimeTarget.value, surface, {
        config_name: props.instance.config_name,
        type: props.instance.type,
      })
    } else {
      await conversations.openSurface(props.instance, surface)
    }
  } catch (err) {
    tellNotResumed(t, err)
  }
}

function onDetach() {
  if (runtimeTarget.value) tabs.detach(runtimeTarget.value)
  menuPosition.value = null
}

const sayWhatWaits = useWaitingToast()

async function endConversation() {
  const instance = props.instance
  const initialTarget = runtimeTarget.value
  if (instance.is_live && (await someoneWorks({ session: instance.runtime_id }))) {
    const action = t("shell.rail.endConversation")
    try {
      await ElMessageBox.confirm(t("shell.rail.endConfirm"), action, {
        type: "warning",
        confirmButtonText: action,
        cancelButtonText: t("common.cancel"),
      })
    } catch {
      return
    }
  }

  const target = runtimeTarget.value || initialTarget
  try {
    const ended = await conversations.endConversation(instance)
    sayWhatWaits(ended?.waiting, "machine.endedLater")
    if (target) tabs.detach(target)
  } catch (error) {
    console.error(t("shell.rail.endError"), error)
    ElMessage.error(t("shell.rail.endError"))
  }
}
</script>

<style scoped>
.rail-item {
  container-type: inline-size;
}
/* In a narrow rail their room goes to the name; the row opens the chat, its menu both. */
@container (max-width: 199px) {
  .rail-item__surface {
    display: none;
  }
}
@media (pointer: coarse) {
  @container (max-width: 319px) {
    .rail-item__surface {
      display: none;
    }
  }
}
</style>
