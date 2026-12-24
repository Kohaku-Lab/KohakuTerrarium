<template>
  <div class="h-full flex flex-col min-h-0" data-test="v2-side-screen">
    <div class="shrink-0 flex items-center gap-2 px-3 py-1 min-h-9 border-b kt-v2-line kt-text-caption text-warm-500">
      <div v-if="tabs.length > 1" role="tablist" class="min-w-0 flex gap-1 overflow-x-auto scrollbar-none" :aria-label="t('side.screen.title')">
        <button v-for="tab in tabs" :key="`${tab.creature}/${tab.place}`" type="button" role="tab" class="shrink-0 h-7 px-2.5 rounded-md whitespace-nowrap" :class="isShown(tab) ? 'bg-warm-200/70 dark:bg-warm-800 text-warm-800 dark:text-warm-100' : 'hover:text-warm-800 dark:hover:text-warm-200'" :aria-selected="isShown(tab)" data-test="screen-tab" @click="choose(tab)">{{ tab.label }}</button>
      </div>
      <span v-else class="min-w-0 truncate"
        ><span class="font-medium text-warm-700 dark:text-warm-200">{{ creature }}</span
        ><template v-if="shownPlace"> · {{ it(`computer.place.${shownPlace}`) }}</template></span
      >
      <SiteChip :node-id="homeNode" />
      <span class="flex-1" />
      <KButton v-if="seen && usable && isCompact" size="sm" icon="i-carbon-keyboard" :aria-label="t('side.screen.keyboard')" @click="viewEl?.focus()" />
      <KButton v-if="mine" size="sm" variant="primary" data-action="give-back" @click="send({ type: 'give_back' })">{{ t("side.screen.giveBack") }}</KButton>
    </div>
    <WorkWindowLine v-if="seen && screen.window" :title="screen.window.title" :users="screen.window.users" :job-id="jobId" class="shrink-0 px-3 py-1 border-b kt-v2-line" />
    <div v-if="mine" class="shrink-0 flex items-center gap-2 px-3 py-1.5 kt-text-caption bg-amber/10 text-amber-shadow dark:text-amber-light" role="status" data-test="screen-held">
      <span class="flex-1 min-w-0">{{ heldText }}</span>
      <KButton v-if="screen.returns_in != null" size="sm" data-action="keep" @click="send({ type: 'keep' })">{{ t("side.screen.keep") }}</KButton>
    </div>
    <p v-if="missed" class="shrink-0 m-0 px-3 py-1.5 kt-text-caption bg-coral/10 text-coral-shadow dark:text-coral-light" role="alert" data-test="screen-missed">{{ t(`side.screen.${missed}`) }}</p>
    <template v-if="seen">
      <p v-for="card in cards" :key="card.program" class="shrink-0 m-0 px-3 py-1.5 kt-text-caption bg-amber/10 text-amber-shadow dark:text-amber-light" role="status" data-test="screen-card">{{ t("side.screen.card", card) }}</p>
    </template>
    <ScreenView v-if="seen" ref="viewEl" :live="live" :size="screen.size" :usable="usable" :held="held" :label="t('side.screen.keyboard')" @step="send({ type: 'input', step: $event })" @fit="fit">
      <Transition name="kt-screen-take">
        <div v-if="!usable" class="kt-v2-float kt-v2-edge absolute bottom-4 left-1/2 -translate-x-1/2 max-w-[90%] flex items-center gap-2.5 rounded-lg border shadow-md pl-3 pr-1.5 py-1.5 kt-text-caption text-warm-700 dark:text-warm-200" data-test="screen-busy">
          <span class="min-w-0 truncate">{{ t("side.screen.working", { name: creature }) }}</span>
          <KButton size="sm" variant="primary" data-action="take" @click="take">{{ t("side.screen.take") }}</KButton>
        </div>
      </Transition>
    </ScreenView>
    <div v-else class="flex-1 flex flex-col items-center justify-center gap-3 px-6 text-center kt-text-caption text-warm-500">
      <span class="i-carbon-screen text-2xl text-warm-400" />
      <p class="m-0 max-w-72" data-test="screen-said">{{ said }}</p>
      <p v-if="error" class="m-0 max-w-96 break-words text-coral" role="alert">{{ SEAT_CLOSED.test(error) ? t("side.screen.seatClosed") : error }}</p>
      <div v-if="access.isOpen('screen')" class="flex flex-wrap justify-center gap-2">
        <KButton v-if="link === 'open' && !screen?.running" size="sm" :disabled="starting" data-action="start" @click="start">{{ t("side.screen.start") }}</KButton>
        <KButton v-if="mayChoose && (link === 'none' || error)" size="sm" :variant="link === 'none' ? 'primary' : 'secondary'" data-action="settings" @click="openSettingsSection('computer')">{{ t("side.screen.settings") }}</KButton>
        <KButton v-if="path && (link === 'none' || link === 'closed')" size="sm" icon="i-carbon-renew" data-action="again" @click="connect">{{ t("side.screen.again") }}</KButton>
      </div>
    </div>
  </div>
</template>

<script setup>
import { computed, ref, watch } from "vue"

import KButton from "@/design/ActionButton.vue"
import { worksAtScreen } from "@/features/chat/tools/screenLink"
import WorkWindowLine from "@/features/chat/tools/WorkWindowLine.vue"
import SiteChip from "@/features/cluster/SiteChip.vue"
import { tabKeyFor } from "@/features/session/model/creatureKeys"
import { useSessionV2 } from "@/features/session/model/sessionContext"
import { screensOf } from "@/features/session/model/sessionModel"
import { useV2T } from "@/features/session/model/v2Strings"
import { focusedCreature } from "@/features/session/model/widgets/widgetData"
import ScreenView from "@/features/session/side/screen/ScreenView.vue"
import { useScreenStream } from "@/features/session/side/screen/useScreenStream"
import { openSettingsSection } from "@/features/settings/store/settingsNav"
import { useDensity } from "@/platform/device/useDensity"
import { useAccessStore } from "@/platform/hosts/access"
import { useAuthStore } from "@/platform/hosts/auth"
import { useI18n } from "@/platform/i18n/i18n"

/**
 * The screens the creatures of a session work at, live beside the chat, one tab each. A desktop that
 * does not run starts when it is shown first. Mouse and keyboard on the picture work at once; while the
 * creature is in the middle of a list of steps, the user takes over first.
 */
const props = defineProps({ payload: { type: Object, default: () => ({}) } })

/** Only the user can open it again, as Windows asks for a password. */
const SEAT_CLOSED = /^the second Windows seat is not /

const ctx = useSessionV2()
const t = useV2T()
const { t: it } = useI18n()
const access = useAccessStore()
const auth = useAuthStore()
const { isCompact } = useDensity()
const viewEl = ref(null)

const creatures = computed(() => (ctx.instance.value?.creatures || []).filter((c) => c?.name))
const names = computed(() => creatures.value.map((c) => c.name))
const all = computed(() => screensOf(ctx.instance.value))
/** `name` when it is here; else the first creature with a screen, or the first of all. */
function known(name) {
  if (name && names.value.includes(name) && (props.payload.creature === name || !all.value.length || all.value.some((one) => one.creature === name))) return name
  return all.value[0]?.creature || names.value[0] || ""
}
const creature = ref(known(props.payload.creature || focusedCreature(ctx.instance.value, ctx.chat.activeTab, ctx.chat._rootSourceName)))
const place = ref("")

/** The machine the creature runs on, while it is away. */
const away = computed(() => ctx.chat.machineAwayAt?.(tabKeyFor(creature.value, ctx.chat._rootSourceName)) || "")
const path = computed(() => {
  const sid = ctx.sessionId.value
  if (!sid || !creature.value || away.value || !access.isOpen("screen")) return ""
  const query = place.value ? `?place=${encodeURIComponent(place.value)}` : ""
  return `/ws/sessions/${encodeURIComponent(sid)}/creatures/${encodeURIComponent(creature.value)}/screen${query}`
})
const { link, places, screen, picture, seen, error, missed, send, fit, connect } = useScreenStream(path)
const live = { picture }

const shownPlace = computed(() => screen.value?.place || place.value || places.value[0] || "")
/** A server that does not tell which screens there are names those of the shown creature. */
const tabs = computed(() => {
  const rows = all.value.length ? all.value : places.value.map((id) => ({ creature: creature.value, place: id }))
  const several = new Set(rows.map((row) => row.creature)).size > 1
  return rows.map((row) => {
    const alone = rows.filter((other) => other.creature === row.creature).length === 1
    const where = it(`computer.place.${row.place}`)
    return { ...row, label: several ? (alone ? row.creature : `${row.creature} · ${where}`) : where }
  })
})
const isShown = (tab) => tab.creature === creature.value && tab.place === shownPlace.value
function choose(tab) {
  creature.value = tab.creature
  place.value = tab.place
}

const homeNode = computed(() => {
  const home = creatures.value.find((c) => c.name === creature.value)?.home_node
  return home || ctx.instance.value?.home_node || "_host"
})
const mayChoose = computed(() => auth.mayChangeHost)
const held = computed(() => screen.value?.holder === "user")
/** Programs that draw on a slower graphics card than this computer has. */
const cards = computed(() => (screen.value?.cards || []).map((card) => ({ ...card, program: card.program.replace(/\.exe$/i, "") })))
const usable = computed(() => held.value || !screen.value?.doing)
/** What the user used in passing goes back by itself; it is named only when the creature waits for it. */
const mine = computed(() => held.value && (!screen.value.in_passing || screen.value.waiting))
function take() {
  send({ type: "take" })
  if (!isCompact.value) viewEl.value?.focus()
}
const heldText = computed(() => {
  const { waiting, returns_in: seconds } = screen.value
  const now = t(waiting ? "side.screen.heldWaiting" : "side.screen.held", { name: creature.value })
  return seconds == null ? now : `${now} ${t("side.screen.returns", { n: seconds })}`
})

/** The call the creature works at this screen with now, which can be stopped here. */
const jobId = computed(() => Object.entries(ctx.chat.runningJobs || {}).find(([, job]) => job.tab === creature.value && worksAtScreen(job))?.[0] || "")

const starting = ref(false)
function start() {
  starting.value = true
  error.value = ""
  send({ type: "start" })
}
/** A desktop that ended while it was shown waits for the user instead. */
let begun = false
watch(path, () => (begun = false), { flush: "sync" })
watch(screen, (now) => {
  if (!now || begun) return
  begun = true
  if (!now.running && !now.error) start()
})
watch([screen, link], () => {
  if (screen.value?.running || screen.value?.error || link.value !== "open") starting.value = false
})

const said = computed(() => {
  if (!access.isOpen("screen")) return t("side.screen.limited")
  if (!creature.value) return t("side.screen.noCreature")
  if (away.value) return it("machine.away", { machine: away.value })
  if (link.value === "none") return t("side.screen.none")
  if (link.value === "closed") return t("side.screen.closed")
  if (starting.value || (screen.value?.running && !error.value)) return t("side.screen.starting")
  return t(link.value === "open" ? "side.screen.off" : "side.screen.connecting")
})

watch(
  () => props.payload,
  () => {
    const wanted = props.payload.creature
    if (!wanted || wanted === creature.value) return
    creature.value = known(wanted)
    place.value = ""
  },
)
watch(names, () => {
  if (names.value.includes(creature.value)) return
  creature.value = known("")
  place.value = ""
})
// Back from the settings, where a place may have been chosen meanwhile.
watch(ctx.focused, (shown) => {
  if (shown && link.value === "none") connect()
})
</script>

<style scoped>
/* A list that is over in a moment shows nothing. */
.kt-screen-take-enter-active {
  transition: opacity 0.15s ease 0.25s;
}
.kt-screen-take-enter-from {
  opacity: 0;
}
</style>
