<template>
  <FolderButton v-model:open="open" class="kt-chat-folder shrink-0 w-11 h-11 flex items-center rounded-xl" :title="t('touch.session.actions')" :opens="t(team.length ? 'touch.session.opensTeam' : 'touch.session.opens')" :says="says" :groups="groups" :asks="asks.length > 0" test-id="chat-folder" data-control="session.folder">
    <ClosedFolder ref="closedEl" data-folder-tile :tinies="tinies" :jobs="jobs" :asks="asks.length > 0" />
  </FolderButton>
</template>

<script setup>
import { computed, onBeforeUnmount, onMounted, ref, watch } from "vue"

import FolderButton from "@/design/folder/FolderButton.vue"
import { ASKS_SIGN } from "@/design/signs"
import { rowWords, stateWords } from "@/design/stateWords"
import { whenIdle } from "@/features/chat/transcript/idle"
import { useModelInventory } from "@/features/models/inventory/useModelInventory"
import { optionTitle, usualOption } from "@/features/models/named/optionWords"
import { shortName } from "@/features/models/named/shortName"
import { findEntry, parseSelector } from "@/features/models/named/selector"
import { stateLine } from "@/features/session/touch/model/inside"
import { stripTabs } from "@/features/session/touch/model/strip"
import ClosedFolder from "@/features/session/phone/folder/ClosedFolder.vue"
import ContextRing from "@/features/session/phone/folder/ContextRing.vue"
import CreatureSign from "@/features/session/phone/folder/CreatureSign.vue"
import { useAsking } from "@/features/session/model/useAsking"
import { useContextFill } from "@/features/session/model/status/useUsage"
import { closedSigns, isCutOff, modelOfCreature, variationsShown } from "@/features/session/phone/folder/chatFolder"
import { useSessionV2 } from "@/features/session/model/sessionContext"
import { useSessionWaits } from "@/features/session/model/useSessionWaits"
import { bareModelName } from "@/features/models/inventory/modelName"
import { formatTokens } from "@/features/session/settings/settingsModel"
import { useAccessStore } from "@/platform/hosts/access"
import { useI18n } from "@/platform/i18n/i18n"
import { useV2T } from "@/platform/i18n/sessionTexts"
import { tabKeyFor } from "@/state/sessions/members/creatureKeys"
import { channelMembers, creatureOfTab, screensOf, whereabouts } from "@/state/sessions/members/creatures"
import { waitersOf } from "@/state/waiting/asks"
import { useRoomsStore } from "@/state/rooms/rooms"

/**
 * The folder at the end of a phone's message box: what goes on in the chat `tabKey`. Closed it shows in small what
 * is in it. Open it has the team to change between, and what the message
 * box of the desktop has: context, compacting, jobs, the model where `modelOutside()` says that it is not beside the folder, its
 * options, the place it works at when that is another one, and whether the creature asks first. `composer` is that of the chat.
 */
const props = defineProps({
  tabKey: { type: String, default: null },
  composer: { type: Object, required: true },
  modelOutside: { type: Function, default: () => false },
})

/** So many letters of a model's name fit into a field. */
const MODEL_LETTERS = 10

const ctx = useSessionV2()
const chat = ctx.chat
const { t } = useI18n()
const vt = useV2T()
const access = useAccessStore()
const inventory = useModelInventory()
const open = ref(false)
const closedEl = ref(null)
const outside = ref(true)
let widths = null
onMounted(() => {
  whenIdle(() => void inventory.ensureLoaded().catch(() => {}))
  const lookOutside = () => (outside.value = props.modelOutside())
  lookOutside()
  const bar = closedEl.value?.$el.closest(".kt-chat-composer__toolbar")
  if (!bar || typeof ResizeObserver === "undefined") return
  widths = new ResizeObserver(lookOutside)
  widths.observe(bar)
})
onBeforeUnmount(() => widths?.disconnect())
watch(open, (now) => {
  if (!now) return
  outside.value = props.modelOutside()
  void inventory.ensureLoaded().catch(() => {})
  asking.load()
})

const rooms = useRoomsStore()
const { asks, left } = useSessionWaits(ctx)
// One that rests while the place it works at does not answer is away.
const rows = computed(() => stripTabs(ctx.instance.value, chat, waitersOf(asks.value), waitersOf(left.value)).map((row) => (row.mark === "idle" && isCutOff(row.creature) ? { ...row, mark: "away", status: "away" } : row)))
const mine = computed(() => rows.value.find((row) => row.key === props.tabKey))
const isChannel = computed(() => !!props.tabKey?.startsWith("ch:"))
const unread = computed(() => rows.value.reduce((sum, row) => sum + (row.unread || 0), 0))
const { activeContext: fill } = useContextFill(ctx, () => props.tabKey)
const jobs = computed(() => Object.keys(chat.runningJobs || {}).length)

const creature = computed(() => (isChannel.value ? null : creatureOfTab(ctx.instance.value, props.tabKey, chat._rootSourceName)))
const name = computed(() => creature.value?.name || "")
const away = computed(() => !!chat.machineAwayAt?.(props.tabKey))
const asking = useAsking(ctx, () => (creature.value?.guest ? "" : name.value))
const selector = computed(() => (creature.value?.guest ? "" : modelOfCreature(ctx.instance.value, chat, name.value)))
const toModel = () => ctx.openSheet("model", { agent: name.value })

/** To the question of the open chat, which stands at its end, else to the chat of who waits first. */
function toAsk() {
  const tabs = waitersOf(asks.value).map((who) => tabKeyFor(who, chat._rootSourceName))
  if (tabs.includes(props.tabKey)) ctx.column.actions.value?.toEnd()
  else if (tabs.length) chat.openTab(tabs[0])
}

function newMark(row) {
  const mark = rooms.newMark(ctx.sessionId.value, row.kind === "creature" ? "" : row.name, row.unread)
  return typeof mark === "number" && mark ? `+${mark}` : mark
}
const team = computed(() => {
  if (rows.value.length < 2) return []
  // Who waits for the user comes first.
  const shown = [...rows.value.filter((row) => row.waits), ...rows.value.filter((row) => !row.waits)]
  return shown.map((row) => ({
    id: `folder-tab-${row.key}`,
    name: row.name,
    value: [newMark(row), row.kind === "creature" && whereabouts(row.creature), row.kind === "creature" && stateWords(row.mark, t)].filter(Boolean).join(" · "),
    heardAs: rowWords({ ...row, beside: whereabouts(row.creature) }, { state: row.mark, unread: row.unread, t }),
    ...(row.kind === "creature" ? { sign: CreatureSign, signProps: { look: row.creature?.look, state: row.mark } } : { icon: "i-carbon-hashtag" }),
    on: row.active,
    asks: row.waits,
    marks: row.kind === "channel" ? { "data-control": `channel.open:${row.name}` } : null,
    run: () => chat.openTab(row.key),
  }))
})

const going = computed(() => {
  const fields = []
  if (asks.value.length) fields.push({ id: "folder-asks", icon: ASKS_SIGN, asks: true, name: t("touch.ask.waits"), value: waitersOf(asks.value).join(", "), run: toAsk })
  if (jobs.value) fields.push({ id: "folder-jobs", icon: "i-carbon-circle-dash animate-spin !text-aquamarine", name: t("touch.session.jobs"), value: String(jobs.value), figures: true, run: () => ctx.openWidget("jobs") })
  if (fill.value?.maxContext) {
    fields.push({ id: "folder-context", sign: ContextRing, signProps: { fill: fill.value, size: 22 }, fill: fill.value, name: t("touch.session.context"), value: `${formatTokens(fill.value.lastPrompt)}/${formatTokens(fill.value.limit)}`, figures: true, run: () => ctx.openWidget("usage") })
    fields.push({ id: "folder-compact", icon: "i-carbon-collapse-all", name: t("chat.compactContext"), disabled: away.value, run: () => props.composer.compact() })
  }
  const place = creature.value?.works_at
  if (place && access.isOpen("workspace")) {
    const gone = isCutOff(creature.value)
    fields.push({ id: "folder-place", icon: gone ? "i-carbon-cloud-offline" : "i-carbon-bare-metal-server", name: t("worksAt.title"), value: [place.label, gone && t("machine.awayShort")].filter(Boolean).join(" · "), run: () => ctx.openSettings("workspace") })
  }
  if (selector.value) {
    if (!outside.value) fields.push({ id: "folder-model", icon: "i-carbon-chip", name: vt("phone.model"), value: shortName(bareModelName(selector.value), MODEL_LETTERS), heardAs: `${vt("phone.model")}: ${bareModelName(selector.value)}`, figures: true, marks: { "data-control": "session.model" }, run: toModel })
    const entry = findEntry(inventory.models.value, selector.value)
    const { selections } = parseSelector(selector.value)
    for (const group of variationsShown(entry, selections)) fields.push({ id: `folder-option-${group}`, icon: "i-carbon-idea", name: optionTitle(group, t), value: selections[group] || usualOption(entry, group) || t("switcher.default"), run: toModel })
  }
  if (asking.told.value) {
    const first = asking.told.value.asks
    fields.push({ id: "folder-asking", icon: first ? "i-carbon-chat" : "i-carbon-play-outline", name: vt("asking.short"), value: vt(first ? "asking.first" : "asking.ahead"), heardAs: `${vt("asking.title", { name: name.value })}: ${vt(first ? "asking.first" : "asking.ahead")}`, run: toModel })
  }
  if (access.isOpen("screen") && screensOf(ctx.instance.value).length) fields.push({ id: "folder-screen", icon: "i-carbon-screen", name: vt("side.screen.title"), marks: { "data-control": "session.screen" }, run: () => ctx.openSide("screen") })
  // What cannot be taken back stands last.
  if (fill.value?.maxContext) fields.push({ id: "folder-clear", icon: "i-carbon-clean", name: t("chat.clearContext"), disabled: away.value, run: () => props.composer.clear() })
  return fields
})
const members = computed(() => (isChannel.value ? channelMembers(ctx.instance.value, props.tabKey.slice(3)).map((one) => one.name) : null))
const tinies = computed(() => closedSigns({ rows: rows.value, mine: mine.value, members: members.value, fields: going.value }))
const groups = computed(() => [
  { id: "team", title: team.value.length ? t("touch.session.with") : "", items: team.value },
  { id: "going", title: team.value.length ? t("touch.session.actions") : "", items: going.value },
])

const says = computed(() => {
  const states = stateLine(rows.value).map((part) => t(...part))
  return [asks.value.length && t("touch.ask.waits"), ...states, fill.value?.maxContext && vt("composer.context", { used: fill.value.lastPrompt.toLocaleString(), max: fill.value.limit.toLocaleString(), pct: fill.value.pct }), jobs.value && `${t("touch.session.jobs")} ${jobs.value}`, unread.value && t("said.unread", { n: unread.value })].filter(Boolean)
})
</script>
