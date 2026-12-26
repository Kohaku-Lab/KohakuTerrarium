<template>
  <AppSheet full :depth="ctx.sheetDepth.value" :title="name" test-id="inside-sheet" @close="ctx.closeSheet()" @back="ctx.backSheet()">
    <div class="grid grid-cols-3 gap-2 px-3.5 pt-3.5">
      <button v-for="tile in tiles" :key="tile.id" type="button" class="kt-v2-canvas kt-v2-line border rounded-xl min-h-[70px] px-1 py-2 flex flex-col items-center justify-center active:bg-warm-200/60 dark:active:bg-warm-800" :data-test="`inside-tile-${tile.id}`" @click="ctx.openWidget(tile.id)">
        <strong class="font-mono text-[17px] leading-[23px] font-semibold" :class="tile.tone || 'text-warm-800 dark:text-warm-100'">{{ tile.value }}</strong>
        <span class="max-w-full truncate text-[13px] text-warm-600 dark:text-warm-400">{{ tile.label }}</span>
      </button>
    </div>

    <button v-if="graph" type="button" class="kt-v2-canvas kt-v2-line block w-[calc(100%-1.75rem)] h-[132px] mx-3.5 mt-3 border rounded-xl px-2 active:bg-warm-200/60 dark:active:bg-warm-800" aria-hidden="true" tabindex="-1" data-test="inside-graph" data-control="session.graph" @click="ctx.setTab('graph')"><LabMiniGraph :session="graph" :width="330" /></button>

    <div :class="HEAD">
      <h3 :class="CAP">{{ t("touch.session.creatures") }} {{ pending ? ctx.instance.value.creature_count : creatures.length }}</h3>
      <button type="button" :class="ADD" :aria-label="`${t('touch.session.add')}: ${t('touch.session.creatures')}`" data-test="inside-add-creature" data-control="session.add-creature" @click="ctx.openAdd('creature')"><span class="i-carbon-add" />{{ t("touch.session.add") }}</button>
    </div>
    <p v-if="pending" class="px-4 py-3 text-[15px] text-warm-600 dark:text-warm-400" role="status" data-test="inside-loading">{{ t("touch.session.loading") }}</p>
    <div v-for="row in creatures" :key="row.key" class="kt-row kt-v2-line flex items-center border-b" :class="row.active ? 'bg-iolite/8' : ''">
      <button type="button" :class="ROW" :aria-current="row.active ? 'true' : undefined" :aria-label="heardAs(row)" :data-test="`inside-creature-${row.name}`" @click="show(row)">
        <span class="w-5 shrink-0 flex justify-center">
          <CreatureMark :state="row.mark" />
        </span>
        <LookFace v-if="row.creature?.look" :id="row.creature.look" :size="30" class="shrink-0 max-[239px]:!hidden" />
        <span class="flex-1 min-w-0">
          <span class="flex items-center gap-1.5 text-[15.5px] leading-[21px]" :class="row.status === 'away' ? 'text-warm-500' : 'text-warm-800 dark:text-warm-100'"
            ><span class="truncate" :class="row.active ? 'font-semibold' : ''">{{ row.name }}</span
            ><span v-if="row.privileged" class="i-carbon-security text-iolite/80 text-sm shrink-0" :title="vt('privileged')" /><GuestMark v-if="row.guest" class="text-sm"
          /></span>
          <span class="block truncate text-[13px] leading-[18px] text-warm-600 dark:text-warm-400">{{ doing(row) }}</span>
        </span>
        <span v-if="row.unread" :class="COUNT">{{ row.unread }}</span>
      </button>
      <button type="button" class="w-12 h-14 shrink-0 flex items-center justify-center text-warm-500 active:bg-warm-200/60 dark:active:bg-warm-800" :aria-label="t('touch.session.aboutCreature', { name: row.name })" :data-test="`inside-about-${row.name}`" @click="ctx.openSheet('agent', { name: row.name })"><span class="i-carbon-information text-lg" /></button>
    </div>

    <div :class="HEAD">
      <h3 :class="CAP">{{ t("touch.session.channels") }} {{ pending ? "" : channels.length }}</h3>
      <LessonEntry v-if="creatures.length > 1" id="channels" :busy="isSessionBusy(ctx.chat)" />
      <button type="button" :class="ADD" :aria-label="`${t('touch.session.add')}: ${t('touch.session.channels')}`" data-test="inside-add-channel" data-control="session.add-channel" @click="ctx.openAdd('channel')"><span class="i-carbon-add" />{{ t("touch.session.add") }}</button>
    </div>
    <div v-for="row in channels" :key="row.key" class="kt-row kt-v2-line flex border-b" :class="row.active ? 'bg-iolite/8' : ''">
      <button type="button" :class="ROW" :aria-current="row.active ? 'true' : undefined" :aria-label="heardAs(row)" :data-test="`inside-channel-${row.name}`" :data-control="`channel.open:${row.name}`" @click="show(row)">
        <span class="w-5 shrink-0 text-center font-semibold text-aquamarine-shadow dark:text-aquamarine-light">#</span>
        <span class="flex-1 min-w-0">
          <span class="block truncate text-[15.5px] leading-[21px] text-warm-800 dark:text-warm-100">{{ row.name }}</span>
          <span v-if="row.detail" class="block truncate text-[13px] leading-[18px] text-warm-600 dark:text-warm-400">{{ row.detail }}</span>
        </span>
        <span v-if="row.unread" :class="COUNT">{{ row.unread }}</span>
      </button>
    </div>

    <h3 class="m-0" :class="HEAD">{{ t("touch.session.tools") }}</h3>
    <div class="grid grid-cols-2 max-[299px]:grid-cols-1 gap-2 px-3.5">
      <button v-for="tool in tools" :key="tool.id" type="button" class="kt-v2-canvas kt-v2-line min-w-0 min-h-12 px-3 border rounded-xl flex items-center gap-2.5 text-left text-[15px] text-warm-800 dark:text-warm-100 active:bg-warm-200/60 dark:active:bg-warm-800" :data-test="`inside-tool-${tool.id}`" :data-control="{ graph: graph ? null : 'session.graph', canvas: 'session.canvas' }[tool.id]" @click="openTool(tool)">
        <span :class="tool.icon" class="text-[17px] text-warm-500 shrink-0" /><span class="flex-1 min-w-0 truncate">{{ tool.label }}</span
        ><span v-if="tool.count" class="shrink-0 font-mono text-[13px] text-warm-500">{{ tool.count }}</span>
      </button>
    </div>

    <div class="kt-v2-line mt-3 min-h-[52px] flex flex-wrap items-center gap-x-3 px-4 border-t text-[15.5px] text-warm-800 dark:text-warm-100" data-test="inside-text-size">
      <span class="i-carbon-text-scale w-5 text-[17px] shrink-0" /><span class="flex-1 min-w-0 basis-22">{{ t("textSize.of", { place: t("textSize.place.chat") }) }}</span
      ><TextSizeSteps place="chat" />
    </div>

    <h3 class="m-0" :class="HEAD">{{ t("touch.session.actions") }}</h3>
    <button v-for="action in actions" :key="action.id" type="button" :class="[ROW, 'kt-v2-line w-full !min-h-[52px] border-x-0 border-b-0 border-t disabled:opacity-40', action.danger ? '!text-coral-shadow dark:!text-coral-light' : '']" :disabled="action.disabled" :data-test="`inside-${action.id}`" @click="action.run"><span :class="action.icon" class="w-5 text-[17px] shrink-0" />{{ action.label }}</button>
    <div class="h-3" />
  </AppSheet>
</template>

<script setup>
import { computed, onBeforeUnmount, onMounted } from "vue"

import AppSheet from "@/design/sheet/AppSheet.vue"
import { rowWords } from "@/design/stateWords"
import CreatureMark from "@/design/marks/CreatureMark.vue"
import GuestMark from "@/design/marks/GuestMark.vue"
import TextSizeSteps from "@/design/textSize/TextSizeSteps.vue"
import { useMachineTexts } from "@/state/machines/useMachineTexts"
import { buildSessions } from "@/features/lab/model/labSessions"
import LabMiniGraph from "@/features/lab/shared/LabMiniGraph.vue"
import LookFace from "@/features/looks/figure/LookFace.vue"
import { useSessionCanvas } from "@/features/session/model/canvas/sessionCanvas"
import { useSessionV2 } from "@/features/session/model/sessionContext"
import { isSessionBusy, rosterPending } from "@/state/sessions/members/creatures"
import { useContextFill } from "@/features/session/model/status/useUsage"
import { useLeftRunning } from "@/features/session/model/status/useLeftRunning"
import { useSessionDrives } from "@/features/session/model/useSessionDrives"
import { useV2T } from "@/platform/i18n/sessionTexts"
import { waitersOf } from "@/state/waiting/asks"
import { INSIDE_TOOLS } from "@/features/session/touch/model/inside"
import { shownJob, stripTabs } from "@/features/session/touch/model/strip"
import { renameSession } from "@/features/history/list/sessionLabelActions"
import { useSessionWaits } from "@/features/session/model/useSessionWaits"
import { useSessionTitle } from "@/state/sessions/names/useSessionTitle"
import { dockPanelList } from "@/ext/kinds/panels/dockPanels"
import { useAccessStore } from "@/platform/hosts/access"
import { useConversationsStore } from "@/state/sessions/conversations"
import { useGraphLiveStore } from "@/features/graph/store/live"
import LessonEntry from "@/features/pointing/lessons/LessonEntry.vue"
import { useI18n } from "@/platform/i18n/i18n"

/**
 * All that is inside a session, on one sheet: its jobs, drives and context,
 * its graph, every creature and channel to talk to, the tools, and what can be
 * done with the conversation and the session.
 */
const emit = defineEmits(["stop"])

const HEAD = "min-h-11 mt-2 flex items-center justify-between pl-4 pr-2 text-[13px] font-semibold text-warm-600 dark:text-warm-400"
const CAP = "m-0 text-[13px] font-semibold"
const ADD = "h-11 px-2 rounded-lg flex items-center gap-1 font-medium whitespace-nowrap text-iolite dark:text-iolite-light"
const ROW = "flex-1 min-w-0 min-h-14 flex items-center gap-3 pl-4 pr-2 py-2 text-left text-[15.5px] text-warm-800 dark:text-warm-100 active:bg-warm-200/60 dark:active:bg-warm-800"
const COUNT = "shrink-0 px-1.5 rounded-full bg-amber-shadow text-white text-[11px] leading-[18px] font-bold"
const FULL_TONE = { warn: "text-amber-shadow dark:text-amber-light", bad: "text-coral" }

const ctx = useSessionV2()
const chat = ctx.chat
const vt = useV2T()
const { t } = useI18n()
const { absentLine } = useMachineTexts()
const access = useAccessStore()
const { asks, left } = useSessionWaits(ctx)
const canvas = useSessionCanvas()
const live = useGraphLiveStore()
const conversations = useConversationsStore()
const { store: drives } = useSessionDrives(ctx)
const { activeContext } = useContextFill(ctx)
const leftBehind = useLeftRunning(ctx, { often: false })
const title = useSessionTitle({ target: () => ctx.instanceId.value, given: () => [ctx.instance.value?.config_name] })

const name = title.name
const rows = computed(() => stripTabs(ctx.instance.value, chat, waitersOf(asks.value), waitersOf(left.value)))
const creatures = computed(() => rows.value.filter((row) => row.kind === "creature"))
const pending = computed(() => rosterPending(ctx.instance.value))
const channels = computed(() => rows.value.filter((row) => row.kind === "channel"))
const graph = computed(() => buildSessions(live.model).find((s) => s.id === ctx.sessionId.value && s.size + s.channels.length > 1) || null)

const tiles = computed(() => {
  const context = activeContext.value
  return [
    { id: "jobs", label: t("touch.session.jobs"), value: pending.value ? "–" : Object.keys(chat.runningJobs || {}).length + leftBehind.rows.value.length },
    { id: "drives", label: t("touch.session.drives"), value: drives.loaded ? drives.order.length : "–" },
    { id: "usage", label: t("touch.session.context"), value: context?.maxContext ? `${context.pct}%` : "–", tone: FULL_TONE[context?.tone] },
  ]
})

const toolKey = ({ open, id }) => (open === "tab" ? `tab.${id}` : `${open}.${id}.title`)
const tools = computed(() => [...INSIDE_TOOLS.filter((tool) => access.isOpen(tool.id)).map((tool) => ({ ...tool, label: tool.label ? t(tool.label) : vt(toolKey(tool)), count: tool.id === "canvas" ? canvas.entries.value.length : 0 })), ...dockPanelList().map((panel) => ({ id: panel.key, icon: panel.icon, label: panel.label, open: "widget" }))])

const savedName = computed(() => conversations.liveRows.find((row) => row.runtime_id === ctx.instanceId.value)?.saved_name || "")
const away = computed(() => ctx.instance.value?.status === "away")
const actions = computed(() => [{ id: "compact", icon: "i-carbon-collapse-all", label: vt("phone.compact"), disabled: away.value || !ctx.column.actions.value, run: () => runInChat("compact") }, { id: "clear", icon: "i-carbon-clean", label: vt("phone.clear"), disabled: away.value || !ctx.column.actions.value, run: () => runInChat("clear") }, ...(savedName.value ? [{ id: "rename", icon: "i-carbon-edit", label: t("lab.history.rename"), run: () => renameSession(t, savedName.value, title.label.value) }] : []), ...(away.value ? [] : [{ id: "stop", icon: "i-carbon-stop-filled-alt", label: t("touch.session.stop"), danger: true, run: stop }])])

function doing(row) {
  const absent = row.status === "away" && absentLine(row.creature)
  if (row.waits) return [t("touch.ask.waits"), absent].filter(Boolean).join(" · ")
  if (row.status === "stopped") return t("touch.session.stopped")
  if (absent) return absent
  if (row.mark === "asked") return [t("question.list"), row.detail].filter(Boolean).join(" · ")
  const job = shownJob(Object.fromEntries(Object.entries(chat.runningJobs || {}).filter(([, j]) => j.tab === row.key)))
  if (row.busy === "outage") return t("outage.state")
  return [job?.name || t(row.busy ? "touch.session.busy" : "touch.session.idle"), row.detail].filter(Boolean).join(" · ")
}

const heardAs = (row) => rowWords({ ...row, beside: row.kind === "channel" ? row.detail : doing(row) }, { unread: row.unread, t })
function show(row) {
  chat.openTab(row.key)
  ctx.setTab("chat")
}

function openTool(tool) {
  if (tool.open === "tab") ctx.setTab(tool.id)
  else if (tool.open === "side") ctx.openSide(tool.id)
  else ctx.openWidget(tool.id)
}

function runInChat(action) {
  const act = ctx.column.actions.value?.[action]
  ctx.setTab("chat")
  act?.()
}

function stop() {
  ctx.setTab("chat")
  emit("stop")
}

onMounted(() => live.acquire())
onBeforeUnmount(() => live.release())
</script>
