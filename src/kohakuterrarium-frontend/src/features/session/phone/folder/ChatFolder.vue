<template>
  <FolderButton v-model:open="open" class="shrink-0 w-11 h-11 flex items-center justify-center rounded-lg active:bg-warm-200/60 dark:active:bg-warm-800" :title="t('touch.session.actions')" :says="says" :groups="groups" :asks="asks.length > 0" test-id="chat-folder" data-control="session.folder">
    <span class="kt-closed-folder kt-v2-card kt-v2-edge border" :class="{ 'is-asking': asks.length, 'is-at-rest': atRest }" aria-hidden="true">
      <span v-if="tells" data-test="closed-state"><CreatureMark :state="asks.length ? 'waiting' : state" /></span>
      <span v-if="fill?.maxContext" :class="TONE[fill.tone]" data-test="closed-context">
        <svg viewBox="0 0 16 16" class="kt-closed-folder__ring -rotate-90">
          <circle cx="8" cy="8" r="6" fill="none" stroke="currentColor" stroke-opacity="0.25" stroke-width="3" />
          <circle cx="8" cy="8" r="6" fill="none" stroke="currentColor" stroke-width="3" :stroke-dasharray="`${(fill.pct / 100) * CIRC} ${CIRC}`" />
        </svg>
      </span>
      <span v-if="jobs" class="font-mono text-aquamarine-shadow dark:text-aquamarine-light" data-test="closed-jobs">{{ jobs > 9 ? "9+" : jobs }}</span>
      <span v-if="unread" class="font-mono text-amber-shadow dark:text-amber-light" data-test="closed-unread">{{ unread > 9 ? "9+" : unread }}</span>
      <span v-else-if="othersTell" data-test="closed-team"><CreatureMark :state="othersState" /></span>
    </span>
  </FolderButton>
</template>

<script setup>
import { computed, ref, watch } from "vue"

import FolderButton from "@/design/folder/FolderButton.vue"
import CreatureMark from "@/design/marks/CreatureMark.vue"
import { ASKS_SIGN } from "@/design/signs"
import { rowWords, stateWords } from "@/design/stateWords"
import { useModelInventory } from "@/features/models/inventory/useModelInventory"
import { optionTitle, usualOption } from "@/features/models/named/optionWords"
import { shortName } from "@/features/models/named/shortName"
import { findEntry, parseSelector } from "@/features/models/named/selector"
import { stateLine, sessionState } from "@/features/session/touch/model/inside"
import { stripTabs } from "@/features/session/touch/model/strip"
import CreatureSign from "@/features/session/phone/folder/CreatureSign.vue"
import { useAsking } from "@/features/session/model/useAsking"
import { useContextFill } from "@/features/session/model/status/useUsage"
import { isCutOff, modelOfCreature, variationsShown } from "@/features/session/phone/folder/chatFolder"
import { useSessionV2 } from "@/features/session/model/sessionContext"
import { useSessionWaits } from "@/features/session/model/useSessionWaits"
import { bareModelName, formatTokens } from "@/features/session/settings/settingsModel"
import { useAccessStore } from "@/platform/hosts/access"
import { useI18n } from "@/platform/i18n/i18n"
import { useV2T } from "@/platform/i18n/sessionTexts"
import { tabKeyFor } from "@/state/sessions/members/creatureKeys"
import { creatureOfTab, screensOf, whereabouts } from "@/state/sessions/members/creatures"
import { waitersOf } from "@/state/waiting/asks"

/**
 * The folder at the end of a phone's message box: what goes on in the chat `tabKey`. Closed it shows up to four
 * signs: how the creature stands, or that somebody waits for the user, how full its context is, how many jobs run,
 * and of a team what is unread or what the others do; at rest the context alone, larger. Open it has the team to change between, and what the message
 * box of the desktop has: context, compacting, jobs, the model where `modelOutside()` says that it is not beside the folder, its
 * options, the place it works at when that is another one, and whether the creature asks first. `composer` is that of the chat.
 */
const props = defineProps({
  tabKey: { type: String, default: null },
  composer: { type: Object, required: true },
  modelOutside: { type: Function, default: () => false },
})

const CIRC = 2 * Math.PI * 6
const TONE = { ok: "text-warm-500 dark:text-warm-400", warn: "text-amber", bad: "text-coral" }
/** So many letters of a model's name fit into a field. */
const MODEL_LETTERS = 10

const ctx = useSessionV2()
const chat = ctx.chat
const { t } = useI18n()
const vt = useV2T()
const access = useAccessStore()
const inventory = useModelInventory()
const open = ref(false)
const outside = ref(false)
watch(open, (now) => {
  if (!now) return
  outside.value = props.modelOutside()
  void inventory.ensureLoaded().catch(() => {})
  asking.load()
})

const { asks, left } = useSessionWaits(ctx)
// One that rests while the place it works at does not answer is away.
const rows = computed(() => stripTabs(ctx.instance.value, chat, waitersOf(asks.value), waitersOf(left.value)).map((row) => (row.mark === "idle" && isCutOff(row.creature) ? { ...row, mark: "away", status: "away" } : row)))
const mine = computed(() => rows.value.find((row) => row.key === props.tabKey))
const others = computed(() => rows.value.filter((row) => row.kind === "creature" && row !== mine.value))
const isChannel = computed(() => !!props.tabKey?.startsWith("ch:"))
const state = computed(() => (isChannel.value ? sessionState(rows.value) : mine.value?.mark || "idle"))
const tells = computed(() => asks.value.length > 0 || state.value !== "idle" || !fill.value?.maxContext)
const othersState = computed(() => {
  const now = sessionState(others.value)
  return now === "idle" && others.value.some((row) => row.mark === "away") ? "away" : now
})
const othersTell = computed(() => othersState.value !== "idle" && others.value.length > 0)
const unread = computed(() => rows.value.reduce((sum, row) => sum + (row.unread || 0), 0))
const { activeContext: fill } = useContextFill(ctx, () => props.tabKey)
const jobs = computed(() => Object.keys(chat.runningJobs || {}).length)

/** Nothing goes on: the ring of the context stands alone. */
const atRest = computed(() => !tells.value && !jobs.value && !unread.value && !othersTell.value)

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

const team = computed(() => {
  if (rows.value.length < 2) return []
  // Who waits for the user comes first.
  const shown = [...rows.value.filter((row) => row.waits), ...rows.value.filter((row) => !row.waits)]
  return shown.map((row) => ({
    id: `folder-tab-${row.key}`,
    name: row.name,
    value: [row.unread && `+${row.unread}`, row.kind === "creature" && whereabouts(row.creature), row.kind === "creature" && stateWords(row.mark, t)].filter(Boolean).join(" · "),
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
    fields.push({ id: "folder-context", icon: "i-carbon-meter", name: t("touch.session.context"), value: `${formatTokens(fill.value.lastPrompt)}/${formatTokens(fill.value.limit)}`, figures: true, run: () => ctx.openWidget("usage") })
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
const groups = computed(() => [
  { id: "team", title: team.value.length ? t("touch.session.with") : "", items: team.value },
  { id: "going", title: team.value.length ? t("touch.session.actions") : "", items: going.value },
])

const says = computed(() => {
  const states = stateLine(rows.value).map((part) => t(...part))
  return [asks.value.length && t("touch.ask.waits"), ...states, fill.value?.maxContext && vt("composer.context", { used: fill.value.lastPrompt.toLocaleString(), max: fill.value.limit.toLocaleString(), pct: fill.value.pct }), jobs.value && `${t("touch.session.jobs")} ${jobs.value}`, unread.value && t("said.unread", { n: unread.value })].filter(Boolean)
})
</script>

<style scoped>
.kt-closed-folder {
  display: flex;
  flex-wrap: wrap;
  align-content: center;
  align-items: center;
  justify-content: center;
  gap: 1px;
  width: 30px;
  height: 30px;
  border-radius: 8px;
}
.kt-closed-folder.is-asking {
  border-color: var(--kt-color-amber, #d4920a);
  background: color-mix(in srgb, var(--kt-color-amber, #d4920a) 18%, var(--v2-card));
}
.kt-closed-folder > span {
  display: flex;
  align-items: center;
  justify-content: center;
  width: 12px;
  height: 12px;
  font-size: 11px;
  line-height: 1;
}
.kt-closed-folder__ring {
  width: 11px;
  height: 11px;
}
.kt-closed-folder.is-at-rest > span,
.kt-closed-folder.is-at-rest .kt-closed-folder__ring {
  width: 19px;
  height: 19px;
}
</style>
