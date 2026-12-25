<template>
  <TouchPage :title="t('touch.lab.graph')" :sub="counts" :scroll="false" test-id="phone-tab-graph" @back="$emit('back')">
    <template v-if="columns === 1" #actions>
      <LessonEntry id="graph" />
      <button type="button" :class="ACTION" :aria-label="t('touch.graph.add')" data-test="graph-add" data-control="session.add-creature" @click="ctx.openAdd('creature')"><span class="i-carbon-add text-xl" /></button>
    </template>
    <GraphSurface v-if="columns === 2" class="flex-1 min-h-0" :store-key="`v2:${ctx.sessionId.value}`" :session-id="ctx.sessionId.value" lock-session />
    <template v-else>
      <div :aria-label="t('touch.lab.graph')" role="tablist" class="shrink-0 grid grid-cols-2 gap-1 mx-3.5 my-3 p-1 rounded-xl bg-warm-200/60 dark:bg-warm-800/70">
        <button v-for="id in ['map', 'list']" :key="id" type="button" role="tab" :aria-selected="view === id" class="min-w-0 h-11 px-2 rounded-lg text-[15px] truncate" :class="view === id ? 'kt-v2-panel shadow-sm font-semibold text-warm-800 dark:text-warm-100' : 'text-warm-600 dark:text-warm-400'" :data-test="`graph-view-${id}`" @click="view = id">{{ t(`touch.graph.${id}`) }}</button>
      </div>
      <p v-if="!graph.columns.length" :class="NOTE">{{ live.error || t("touch.session.loading") }}</p>
      <GraphWords v-else-if="view === 'list'" class="flex-1 min-h-0" :graph="graph" @open="openLinks" />
      <GraphMap v-else class="flex-1 min-h-0" :graph="graph" :selected="selected" :waiting="waiters" :asked="asked" @select="selected = $event" />
      <footer v-if="view === 'map' && picked" :class="FOOT" class="gap-1 min-h-14" data-test="graph-picked">
        <span class="flex-1 min-w-0 pl-2">
          <span class="block truncate text-[15px] leading-5 font-semibold text-warm-800 dark:text-warm-100">{{ picked.kind === "channel" ? `# ${picked.name}` : picked.name }}</span>
          <span class="block truncate text-[13px] leading-[18px] text-warm-600 dark:text-warm-400">{{ picked.line }}</span>
        </span>
        <button v-if="picked.kind === 'creature'" type="button" :class="ACTION" :aria-label="t('touch.session.aboutCreature', { name: picked.name })" data-test="graph-about" @click="ctx.openSheet('agent', { name: picked.name })"><span class="i-carbon-information text-xl" /></button>
        <button type="button" :class="ACTION" :aria-label="t('touch.graph.linksOf', { name: picked.name })" data-test="graph-links" data-control="graph.links" @click="openLinks(selected)"><span class="i-carbon-connect text-xl" /></button>
        <button type="button" class="shrink-0 h-11 px-4 ml-1 rounded-xl bg-iolite text-white active:bg-iolite-shadow text-[15px] font-medium whitespace-nowrap" data-test="graph-chat" @click="openChat">{{ t("touch.graph.chat") }}</button>
      </footer>
      <footer v-else-if="view === 'map'" :class="FOOT" class="flex-wrap gap-x-4 gap-y-1 min-h-14 !px-4 text-[13px] text-warm-600 dark:text-warm-400" data-test="graph-legend">
        <span v-for="item in legend" :key="item.id" class="flex items-center gap-1.5 whitespace-nowrap"
          ><svg width="18" height="14" aria-hidden="true" :class="item.tone">
            <template v-if="item.arrow">
              <path d="M0,7 H10" fill="none" stroke="currentColor" stroke-width="2" :stroke-dasharray="item.id === 'direct' ? '4 2' : null" />
              <path d="M17,7 l-7,-5 v10 z" fill="currentColor" />
            </template>
            <template v-else>
              <circle cx="9" cy="7" r="5" :fill="item.id === 'listens' ? 'none' : 'currentColor'" stroke="currentColor" stroke-width="2.5" />
              <circle v-if="item.id === 'both'" cx="9" cy="7" r="2.2" class="fill-warm-50 dark:fill-warm-900" />
            </template></svg
          >{{ t(`touch.graph.${item.id}`) }}</span
        >
      </footer>
    </template>
  </TouchPage>
</template>

<script setup>
import { computed, onBeforeUnmount, onMounted, ref } from "vue"

import { useMachineTexts } from "@/state/machines/useMachineTexts"
import { tabKeyFor } from "@/state/sessions/members/creatureKeys"
import LessonEntry from "@/features/pointing/lessons/LessonEntry.vue"
import { useSessionV2 } from "@/features/session/model/sessionContext"
import { ACTION, FOOT, NOTE } from "@/features/session/touch/files/look"
import GraphMap from "@/features/session/touch/graph/GraphMap.vue"
import GraphWords from "@/features/session/touch/graph/GraphWords.vue"
import { phoneGraph } from "@/features/session/touch/graph/phoneGraph"
import { waitersOf } from "@/state/waiting/asks"
import { stripTabs } from "@/features/session/touch/model/strip"
import { useSessionWaits } from "@/features/session/model/useSessionWaits"
import { GraphSurface } from "@/features/graph/lazyGraphSurface"
import TouchPage from "@/features/phone/TouchPage.vue"
import { useGraphLiveStore } from "@/features/graph/store/live"
import { useI18n } from "@/platform/i18n/i18n"
import { useShellKind } from "@/platform/device/useShellKind"

/**
 * The session's graph on a phone, drawn or in words. A tap on a creature or
 * channel lights what it is linked to; from there one opens its chat, its
 * facts or its connections. Beside a list there is room for the graph itself.
 */
defineEmits(["back"])

const AQUA = "text-aquamarine"
const STATES = { busy: "touch.session.busy", stopped: "touch.session.stopped", paused: "touch.graph.paused", error: "touch.graph.failed" }

const ctx = useSessionV2()
const { columns } = useShellKind()
const { t } = useI18n()
const { absentLine } = useMachineTexts()
const live = useGraphLiveStore()
const { asks, left } = useSessionWaits(ctx)

const view = ref("map")
const selected = ref(null)

const order = computed(() =>
  stripTabs(ctx.instance.value, ctx.chat, [])
    .filter((row) => row.kind === "creature")
    .map((row) => row.name),
)
const graph = computed(() => phoneGraph(live.model, live.model.memberToSession?.[ctx.sessionId.value] || ctx.sessionId.value, { focusId: selected.value, order: order.value }))
const channels = computed(() => graph.value.rows.filter((row) => row.kind === "channel"))
const counts = computed(() => (graph.value.columns.length ? `${t("touch.session.creatures")} ${graph.value.columns.length} · ${t("touch.session.channels")} ${channels.value.length}` : ""))
const waiters = computed(() => waitersOf(asks.value))
const asked = computed(() => waitersOf(left.value))
const both = computed(() => channels.value.some((row) => row.cells.some((cell) => cell.send && cell.listen)))
const legend = computed(() => [{ id: "sends", tone: AQUA }, { id: "listens", tone: AQUA }, ...(both.value ? [{ id: "both", tone: AQUA }] : []), ...["direct", "wire"].filter((kind) => graph.value.rows.some((row) => row.kind === kind)).map((id) => ({ id, arrow: true, tone: id === "wire" ? "text-sapphire dark:text-sapphire-light" : "text-sage" }))].filter((item) => item.arrow || channels.value.length))

const picked = computed(() => {
  const creature = graph.value.columns.find((column) => column.id === selected.value)?.creature
  if (creature) {
    const state = waiters.value.includes(creature.name) ? "touch.ask.waits" : creature.outage ? "outage.state" : STATES[creature.status] || (asked.value.includes(creature.name) ? "question.list" : "touch.session.idle")
    const line = creature.status === "away" ? absentLine(creature) : [t(state), creature.model].filter(Boolean).join(" · ")
    return { kind: "creature", name: creature.name, line }
  }
  const channel = channels.value.find((row) => row.id === selected.value)?.channel
  return channel ? { kind: "channel", name: channel.name, line: channel.description || t("touch.graph.heard", { n: channel.listeners.length }) } : null
})

function openLinks(id) {
  const kind = graph.value.columns.some((column) => column.id === id) ? "creature" : "channel"
  ctx.openSheet("links", { kind, id })
}

function openChat() {
  const { kind, name } = picked.value
  ctx.chat.openTab(kind === "channel" ? `ch:${name}` : tabKeyFor(name, ctx.chat._rootSourceName))
  ctx.setTab("chat")
}

onMounted(() => live.acquire())
onBeforeUnmount(() => live.release())
</script>
