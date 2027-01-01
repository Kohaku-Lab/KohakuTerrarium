<template>
  <aside ref="panelEl" class="kt-tap kt-v2-panel kt-v2-edge h-full shrink-0 flex flex-col border-r" :class="[collapsed ? 'w-12' : '', floating ? 'absolute left-0 top-0 z-40 max-w-full shadow-lg' : 'relative']" :style="collapsed ? null : { width: `${width}px` }" data-region :aria-label="`${t('rail.agents')}, ${t('rail.channels')}`" data-test="conversation-rail">
    <header class="h-10 [@media(pointer:coarse)]:h-11 shrink-0 flex items-center" :class="collapsed ? 'justify-center' : 'justify-end pr-3 [@media(pointer:coarse)]:pr-1'">
      <button class="w-7 h-7 rounded-md flex items-center justify-center text-warm-400 hover:text-warm-700 dark:hover:text-warm-200 hover:bg-warm-200/60 dark:hover:bg-warm-800" :title="collapsed ? t('rail.expand') : t('rail.collapse')" data-test="conversation-rail-toggle" @click="toggle">
        <span :class="collapsed ? 'i-carbon-side-panel-open' : 'i-carbon-side-panel-close'" />
      </button>
    </header>
    <div class="relative flex-1 min-h-0 overflow-y-auto pb-3" :class="collapsed ? 'px-1.5 [@media(pointer:coarse)]:px-0.5' : 'px-2'">
      <section v-for="group in groups" :key="group.id" class="mb-3">
        <div v-if="!collapsed" class="group flex items-center gap-1 pl-2 pr-1 [@media(pointer:coarse)]:pr-0 pb-1 [@media(pointer:coarse)]:pb-0 kt-text-micro font-semibold text-warm-400">
          <h2 class="m-0 flex items-center gap-1 text-[length:inherit] font-[inherit]">
            <span>{{ t(`rail.${group.id}`) }}</span> <span class="font-mono font-normal">{{ group.items.length }}</span>
          </h2>
          <span class="flex-1" />
          <LessonEntry v-if="group.id === 'channels' && hasTeam" id="channels" small :busy="isSessionBusy(chat)" />
          <button type="button" class="w-5 h-5 rounded flex items-center justify-center text-warm-400 hover:text-iolite hover:bg-iolite/10" :title="t(group.id === 'agents' ? 'add.addAgent' : 'add.addChannel')" :data-test="`rail-add-${group.id}`" :data-control="group.id === 'agents' ? 'session.add-creature' : 'session.add-channel'" @click="ctx.openAdd(group.id === 'agents' ? 'creature' : 'channel')"><span class="i-carbon-add" /></button>
        </div>
        <div v-else-if="group.id === 'channels' && group.items.length" class="kt-v2-line mx-1.5 mb-2 border-t" />
        <div v-for="o in group.items" :key="o.creature?.creature_id || o.key" v-bind="group.order.row(group.idOf(o))" class="kt-v2-rail-row relative" @contextmenu="openMenu(o, contextMenuAnchor($event), $event)" :class="{ 'can-pair': !collapsed && canPair(o), 'can-more': !collapsed && hasMore(o), 'is-beside': !collapsed && o.key === beside, 'is-open': !collapsed && hasTeam && o.key === chat.activeTab, 'opacity-50': group.order.dragged.value === group.idOf(o) }">
          <DropLine :side="group.order.line(group.idOf(o))" />
          <button aria-keyshortcuts="Alt+ArrowUp Alt+ArrowDown" :data-control="o.kind === 'channel' ? `channel.open:${o.name}` : null" class="kt-v2-rail-pick relative w-full flex items-center rounded-lg kt-text-body transition-colors" :class="[collapsed ? 'h-9 justify-center' : 'min-h-8 gap-2 px-2', !collapsed && underName(o) ? 'py-1' : '', o.key === chat.activeTab ? 'bg-iolite/12 text-iolite-shadow dark:text-iolite-light font-medium' : o.key === beside ? 'bg-warm-200/60 dark:bg-warm-800 text-warm-800 dark:text-warm-100 font-medium' : 'text-warm-600 dark:text-warm-300 hover:bg-warm-200/60 dark:hover:bg-warm-800']" :title="titleOf(o)" :aria-label="heardAs(o)" :aria-current="o.key === chat.activeTab || undefined" :data-test="`switch-${o.key}`" @click="pick(o, $event)">
            <template v-if="collapsed">
              <span class="relative w-7 h-7 flex items-center justify-center kt-text-micro font-semibold" :class="[o.kind === 'channel' ? 'rounded-md' : 'rounded-full uppercase', badgeTone(o)]">
                <template v-if="o.kind === 'channel'"><span class="opacity-60">#</span>{{ o.name.slice(0, 1) }}</template>
                <LookFace v-else :id="o.creature.look" :size="28">{{ labelOf(o).slice(0, 1) }}</LookFace>
                <span v-if="o.kind === 'creature'" class="kt-v2-panel absolute -right-0.5 -bottom-0.5 w-2.5 h-2.5 rounded-full flex items-center justify-center"><CreatureMark :state="stateOf(o)" class="kt-text-micro" /></span>
                <span v-if="unread(o)" class="absolute -right-0.5 -top-0.5 w-2 h-2 rounded-full bg-amber" />
              </span>
            </template>
            <template v-else>
              <span v-if="o.kind === 'channel'" class="w-3 text-center text-aquamarine-shadow dark:text-aquamarine-light">#</span>
              <span v-else class="w-3 shrink-0 flex justify-center"><CreatureMark :state="stateOf(o)" /></span>
              <LookFace v-if="o.kind === 'creature'" :id="o.creature.look" :size="22" />
              <span v-if="o.kind === 'creature'" class="min-w-0 flex-1 flex flex-col text-left leading-tight">
                <InlineName class="truncate" :value="labelOf(o)" :disabled="!ctx.canRenameCreature?.(o.creature)" :rename="(name) => ctx.renameCreature(o.creature, name)" />
                <span v-if="underName(o)" class="truncate kt-text-caption font-normal text-warm-500" :data-test="`rail-config-${o.key}`">{{ underName(o) }}</span>
              </span>
              <InlineName v-else class="truncate flex-1 text-left" :value="labelOf(o)" :disabled="!ctx.canRenameChannel?.(o.channel)" :rename="(name) => ctx.renameChannel(o.channel, name)" />
              <span v-if="o.privileged" class="kt-v2-rail-mark i-carbon-security text-iolite/80 shrink-0" />
              <GuestMark v-if="o.guest" class="kt-v2-rail-mark" />
              <span v-if="unread(o)" class="kt-v2-rail-mark px-1.5 rounded-full bg-amber-shadow text-white kt-text-micro leading-4 font-bold shrink-0">{{ newMark(o) }}</span>
            </template>
          </button>
          <WaitingLine v-if="!collapsed" :marked="isAsking(stateOf(o))" :asks="waitsOf(o)" :name="o.name" class="max-w-full pl-7 pr-2 pb-1 kt-text-caption" @pick="chat.openTab(o.key)" />
          <button v-if="!collapsed && hasMore(o)" type="button" class="kt-v2-rail-more absolute right-1 top-1 [@media(pointer:coarse)]:right-0 [@media(pointer:coarse)]:top-0 w-6 h-6 rounded flex items-center justify-center text-warm-400 hover:text-iolite hover:bg-iolite/10" :title="t('dock.more')" :aria-label="`${t('dock.more')}: ${labelOf(o)}`" :data-test="`more-${o.key}`" @click="openMenu(o, buttonMenuAnchor($event), $event)"><span class="i-carbon-overflow-menu-horizontal" /></button>
          <button v-if="!collapsed && (canPair(o) || o.key === beside)" type="button" :class="hasMore(o) ? 'right-7 [@media(pointer:coarse)]:right-11' : 'right-1 [@media(pointer:coarse)]:right-0'" class="kt-v2-rail-pair absolute top-1 [@media(pointer:coarse)]:top-0 w-6 h-6 rounded flex items-center justify-center text-warm-400 hover:text-iolite hover:bg-iolite/10" :title="t(o.key === beside ? 'rail.closeBeside' : 'rail.openBeside')" :aria-label="`${t(o.key === beside ? 'rail.closeBeside' : 'rail.openBeside')}: ${labelOf(o)}`" :data-test="`beside-${o.key}`" @click="o.key === beside ? emit('close-beside') : emit('open-beside', o.key)"><span :class="o.key === beside ? 'i-carbon-close' : 'i-carbon-split-screen'" /></button>
        </div>
        <button v-if="collapsed && group.id === 'agents'" type="button" class="w-full h-9 flex items-center justify-center" :title="t('add.title')" data-test="rail-add-collapsed" @click="ctx.openAdd('creature')">
          <span class="w-7 h-7 rounded-full border border-dashed border-warm-400 flex items-center justify-center text-warm-500 hover:text-iolite hover:border-iolite"><span class="i-carbon-add" /></span>
        </button>
        <span class="sr-only" role="status">{{ group.order.said.value }}</span>
      </section>
    </div>
    <GraphContextMenu v-if="menu" :x="menu.x" :y="menu.y" :flip-y="menu.flipY" :align="menu.align" :title="labelOf(menu.row)" :items="menuItems" @pick="pickMenu" @close="menu = null" />
    <Teleport v-if="removing" to="body">
      <ModalShell @close="closeRemoval">
        <template #title>{{ it("graph.action.removeCreature") }}</template>
        <RemoveCreature :creature-id="removing" @close="closeRemoval" />
      </ModalShell>
    </Teleport>
    <div v-if="!collapsed" class="kt-v2-grip -right-[5px]" :class="{ 'is-dragging': dragging }" :title="it('shell.rail.resize')" :aria-label="it('grip.width', { name: `${t('rail.agents')}, ${t('rail.channels')}` })" :aria-description="it('grip.hint')" data-test="conversation-rail-grip" v-bind="grip" />
  </aside>
</template>

<script setup>
import { computed, ref } from "vue"

import { rowWords } from "@/design/stateWords"
import CreatureMark from "@/design/marks/CreatureMark.vue"
import DropLine from "@/design/marks/DropLine.vue"
import LookFace from "@/features/looks/figure/LookFace.vue"
import GuestMark from "@/design/marks/GuestMark.vue"
import InlineName from "@/design/InlineName.vue"
import ModalShell from "@/design/ModalShell.vue"
import { buttonMenuAnchor, contextMenuAnchor } from "@/design/menu/useFloatingMenu"
import GraphContextMenu from "@/design/menu/GraphContextMenu.vue"
import { useGiveBack } from "@/features/budding/useGiveBack"
import LessonEntry from "@/features/pointing/lessons/LessonEntry.vue"
import { useResizableWidth } from "@/design/split/useResizableWidth"
import { useSidePanel } from "@/design/split/useSidePanel"
import { useSessionV2 } from "@/features/session/model/sessionContext"
import { configNameOf, conversationOptions, creatureState, creatureWork, isSessionBusy, orderIdOf, whereabouts } from "@/state/sessions/members/creatures"
import { useOwnOrder } from "@/features/session/model/useOwnOrder"
import { useSessionWaits } from "@/features/session/model/useSessionWaits"
import { useV2T } from "@/platform/i18n/sessionTexts"
import RemoveCreature from "@/features/session/status/RemoveCreature.vue"
import { makeCreature } from "@/state/tabs/studioDoor"
import { loadPart } from "@/platform/pageVersion/lazyView"
import { useConversationsStore } from "@/state/sessions/conversations"
import { useSessionTitle } from "@/state/sessions/names/useSessionTitle"
import { useRoomsStore } from "@/state/rooms/rooms"
import { isAsking } from "@/state/waiting/asks"
import WaitingLine from "@/features/waiting/WaitingLine.vue"
import { useI18n } from "@/platform/i18n/i18n"

/**
 * The Chat tab's left list of conversations: agents (privileged first, or as the user
 * dragged them) and designed channels, one click each, with busy, status, unread and
 * waiting marks, and under a waiting agent what it asks; each header's + opens the "Add to session" dialog. A row's button,
 * or Ctrl/Cmd+click, opens it beside the active conversation (`beside` is
 * the one there now). The menu of an agent also gives it another look, lets it become two, takes a bud back, makes a creature of it in Studio and removes it, after the question the graph asks; that of a creature alone deletes the conversation. Resizable by its grip, or collapsed to an icon column; both choices are remembered.
 * A chat of little width has the icon column.
 */
/** In rem: the conversation keeps its smallest width beside it. */
const ROOM = 32
const props = defineProps({
  beside: { type: String, default: "" },
  canOpenBeside: { type: Boolean, default: false },
})
const emit = defineEmits(["open-beside", "close-beside"])
const ctx = useSessionV2()
const chat = ctx.chat
const rooms = useRoomsStore()
const conversations = useConversationsStore()
const title = useSessionTitle({ target: () => ctx.instanceId.value, given: () => [ctx.instance.value?.config_name] })
const t = useV2T()
const { t: it } = useI18n()
const giveBack = useGiveBack()

const panelEl = ref(null)
const { collapsed, floating, fold, toggle } = useSidePanel({ key: "kt.v2.rail.collapsed", panel: panelEl, room: ROOM })
const { width, dragging, grip } = useResizableWidth({ key: "kt.v2.rail.width", min: 140, max: 360, initial: 176 })
const options = computed(() => conversationOptions(ctx.instance.value, chat._rootSourceName))
const ofKind = (kind) => options.value.filter((o) => o.kind === kind)
const agentId = (o) => orderIdOf(o.creature)
const channelId = (o) => o.name
const agentOrder = useOwnOrder(ctx, "creatures", () => ofKind("creature").map((o) => ({ id: agentId(o), name: o.name })))
const channelOrder = useOwnOrder(ctx, "channels", () => ofKind("channel").map((o) => ({ id: channelId(o), name: o.name })))
const groups = computed(() =>
  [
    { id: "agents", items: ofKind("creature"), idOf: agentId, order: agentOrder },
    { id: "channels", items: ofKind("channel"), idOf: channelId, order: channelOrder },
  ].filter((g) => g.items.length || !collapsed.value),
)

const hasTeam = computed(() => options.value.filter((o) => o.kind === "creature").length > 1)

const canPair = (o) => props.canOpenBeside && o.key !== chat.activeTab && o.key !== props.beside
function pick(o, event) {
  if ((event.ctrlKey || event.metaKey) && canPair(o)) emit("open-beside", o.key)
  else chat.openTab(o.key)
  fold()
}
const idOf = (o) => o.creature?.creature_id || o.creature?.id || ""
const canRemove = (o) => o.kind === "creature" && options.value.filter((one) => one.kind === "creature").length > 1 && !!idOf(o) && !!ctx.canRenameCreature?.(o.creature)
// Of a creature alone the whole conversation is deleted, once it is saved.
const savedName = computed(() => conversations.liveRows.find((row) => row.runtime_id === ctx.instanceId.value)?.saved_name || "")
const canDeleteAll = (o) => o.kind === "creature" && !hasTeam.value && !!savedName.value
const canChangeLook = (o) => o.kind === "creature" && ctx.canChangeLook(o.creature)
const canKeep = (o) => o.kind === "creature" && !o.guest && !!idOf(o) && !!ctx.canRenameCreature?.(o.creature)
// What its own button offers; the menu of a right click has all of it.
const canBud = (o) => o.kind === "creature" && ctx.canBecomeTwo(o.creature)
const hasMore = (o) => canChangeLook(o) || canBud(o) || canRemove(o) || canDeleteAll(o)

const menu = ref(null)
// The creature whose removal is asked about, by id.
const removing = ref("")
const menuItems = computed(() => {
  if (!menu.value) return []
  const { row } = menu.value
  const items = []
  if (canPair(row)) items.push({ id: "beside", label: t("rail.openBeside"), icon: "i-carbon-split-screen" })
  if (canChangeLook(row)) items.push({ id: "look", label: it("looks.change"), icon: "i-carbon-color-palette" })
  if (canBud(row)) items.push({ id: "bud", label: it("budding.menu"), icon: "i-carbon-sprout" })
  if (canBud(row) && row.creature.bud_of) items.push({ id: "give-back", label: it("budding.giveBack", { of: row.creature.bud_of.name }), icon: "i-carbon-reply" })
  if (canKeep(row)) items.push({ id: "make-creature", label: it("shell.leave.creature"), icon: "i-carbon-bee" })
  if (canRemove(row)) items.push({ id: "remove", label: it("graph.action.removeCreature"), icon: "i-carbon-trash-can", danger: true })
  if (canDeleteAll(row)) items.push({ id: "delete-session", label: t("rail.deleteSession"), icon: "i-carbon-trash-can", danger: true })
  return items
})
function openMenu(row, anchor, event) {
  if (!canPair(row) && !hasMore(row) && !canKeep(row)) return
  event.preventDefault()
  menu.value = { row, ...anchor }
}
function pickMenu(id) {
  const { row } = menu.value
  menu.value = null
  if (id === "beside") emit("open-beside", row.key)
  else if (id === "look") ctx.changeLook(row.creature)
  else if (id === "bud") ctx.becomeTwo(row.creature)
  else if (id === "give-back") void giveBack(ctx.sessionId.value, row.creature)
  else if (id === "make-creature") void makeCreature(ctx.sessionId.value, idOf(row))
  else if (id === "delete-session") void deleteAll()
  else removing.value = idOf(row)
}
/** As in History: after one question, with a way back. */
async function deleteAll() {
  const name = savedName.value
  const { deleteSession } = await loadPart(() => import("@/features/history/list/deletion/deleteSession"))
  await deleteSession(it, { name, label: title.label.value || name, live: true })
}
function closeRemoval() {
  removing.value = ""
  void ctx.refresh()
}
const labelOf = (o) => o.name
// Its machine, when that is another one, and what it was made from.
const underName = (o) => [whereabouts(o.creature), configNameOf(o.creature)].filter(Boolean).join(" · ")
const titleOf = (o) => [labelOf(o), o.privileged && t("privileged"), whereabouts(o.creature)].filter(Boolean).join(" · ")
const heardAs = (o) => rowWords({ name: labelOf(o), kind: o.kind, privileged: o.privileged, beside: whereabouts(o.creature) || underName(o) }, { state: o.kind === "creature" && stateOf(o), unread: unread(o) && chat.unreadCounts[o.key], t: it })
function badgeTone(o) {
  if (o.key === chat.activeTab) return "bg-iolite text-white"
  if (o.kind === "channel") return "bg-aquamarine/15 text-aquamarine"
  return "bg-warm-200 dark:bg-warm-700 text-warm-700 dark:text-warm-200"
}
// Busy while streaming or while the turn waits on this agent's own background
// jobs; untagged jobs belong to no single agent in the rail.
const { openBy, markBy } = useSessionWaits(ctx)
const waitsOf = (o) => (o.kind === "creature" ? openBy(o.name) : [])
const stateOf = (o) => markBy(o.name, creatureState(o.status, creatureWork(chat, o.key)))
const unread = (o) => !!chat.unreadCounts[o.key] && o.key !== chat.activeTab
const newMark = (o) => rooms.newMark(ctx.sessionId.value, o.kind === "channel" ? o.name : "", chat.unreadCounts[o.key])
</script>

<style scoped>
.kt-v2-rail-pair,
.kt-v2-rail-more {
  opacity: 0;
}
.kt-v2-rail-row:hover :is(.kt-v2-rail-pair, .kt-v2-rail-more),
.kt-v2-rail-pair:focus-visible,
.kt-v2-rail-more:focus-visible,
.is-beside .kt-v2-rail-pair,
.is-open .kt-v2-rail-more {
  opacity: 1;
}
/* The button takes the place of the row's marks while it shows. */
:is(.can-pair, .can-more):is(:hover, :has(:focus-visible)) .kt-v2-rail-pick,
.is-open.can-more .kt-v2-rail-pick,
.is-beside .kt-v2-rail-pick {
  padding-right: 2rem;
}
.can-more:is(.can-pair, .is-beside):is(:hover, :has(:focus-visible)) .kt-v2-rail-pick,
.can-more.is-beside .kt-v2-rail-pick {
  padding-right: 3.5rem;
}
:is(.can-pair, .can-more):hover .kt-v2-rail-mark {
  display: none;
}
@media (pointer: coarse) {
  .kt-v2-rail-pair,
  .kt-v2-rail-more {
    opacity: 1;
  }
  :is(.can-pair, .can-more, .is-beside) .kt-v2-rail-pick {
    padding-right: 2rem;
  }
  .can-more:is(.can-pair, .is-beside) .kt-v2-rail-pick {
    padding-right: 4.75rem;
  }
  :is(.can-pair, .can-more):hover .kt-v2-rail-mark {
    display: inline-block;
  }
}
</style>
