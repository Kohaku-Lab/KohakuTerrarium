<template>
  <LiveScreen :stream="stream" :name="creature" :place="shownPlace" :working="working" :blocked="blocked" :kept="kept" data-test="v2-side-screen">
    <template #head>
      <div v-if="tabs.length > 1" role="tablist" class="min-w-0 flex gap-1 overflow-x-auto scrollbar-none" :aria-label="t('side.screen.title')">
        <button v-for="tab in tabs" :key="`${tab.creature}/${tab.place}`" type="button" role="tab" class="shrink-0 h-7 px-2.5 rounded-md whitespace-nowrap" :class="isShown(tab) ? 'bg-warm-200/70 dark:bg-warm-800 text-warm-800 dark:text-warm-100' : 'hover:text-warm-800 dark:hover:text-warm-200'" :aria-selected="isShown(tab)" :title="tab.title" data-test="screen-tab" @click="choose(tab)">{{ tab.label }}</button>
      </div>
      <span v-else class="min-w-0 truncate"
        ><span class="font-medium text-warm-700 dark:text-warm-200">{{ creature }}</span
        ><template v-if="shownPlace"> · {{ it(`computer.place.${shownPlace}`) }}</template></span
      >
      <SiteChip :node-id="homeNode" />
    </template>
    <template #window="{ window }"><WorkWindowLine :title="window.title" :users="window.users" :job-id="jobId" /></template>
    <template #ways>
      <KButton v-if="mayChoose && (link === 'none' || error)" size="sm" :variant="link === 'none' ? 'primary' : 'secondary'" data-action="settings" @click="openSettingsSection('computer')">{{ t("side.screen.settings") }}</KButton>
    </template>
  </LiveScreen>
</template>

<script setup>
import { computed, ref, watch } from "vue"

import KButton from "@/design/ActionButton.vue"
import { BROWSER, lastPlaceOf, placesOfTurn, worksAtScreen } from "@/features/chat/tools/screen/screenLink"
import WorkWindowLine from "@/features/chat/tools/WorkWindowLine.vue"
import SiteChip from "@/features/cluster/SiteChip.vue"
import { tabKeyFor } from "@/features/session/model/creatureKeys"
import { provideConversationFiles } from "@/features/session/model/files/conversationFiles"
import { useSessionV2 } from "@/features/session/model/sessionContext"
import { isCreatureBusy, screensOf } from "@/features/session/model/creatures"
import { useV2T } from "@/features/session/model/v2Strings"
import { focusedCreature } from "@/features/session/model/widgets/widgetData"
import LiveScreen from "@/features/session/side/screen/LiveScreen.vue"
import { firstDesk } from "@/features/session/side/screen/sessionScreens"
import { screenPath, useScreenStream } from "@/features/session/side/screen/useScreenStream"
import { openSettingsSection } from "@/features/settings/store/settingsNav"
import { useAccessStore } from "@/platform/hosts/access"
import { useAuthStore } from "@/platform/hosts/auth"
import { useI18n } from "@/platform/i18n/i18n"

/**
 * The screens the creatures of a session work at, live beside the chat, one tab each: desktops and
 * browsers. Opened without a place, it shows the one the creature worked at last. A file that was
 * downloaded opens as one of the creature's.
 */
const props = defineProps({ payload: { type: Object, default: () => ({}) } })

const ctx = useSessionV2()
const t = useV2T()
const { t: it } = useI18n()
const access = useAccessStore()
const auth = useAuthStore()

const creatures = computed(() => (ctx.instance.value?.creatures || []).filter((c) => c?.name))
const names = computed(() => creatures.value.map((c) => c.name))
const all = computed(() => screensOf(ctx.instance.value))
/** `name` when it is here; else the first creature with a screen, or the first of all. */
function known(name) {
  if (name && names.value.includes(name) && (props.payload.creature === name || !all.value.length || all.value.some((one) => one.creature === name))) return name
  return all.value[0]?.creature || names.value[0] || ""
}
const creature = ref(known(props.payload.creature || focusedCreature(ctx.instance.value, ctx.chat.activeTab, ctx.chat._rootSourceName)))
provideConversationFiles(ctx, () => creature.value, { inSide: true })
const tabKey = computed(() => tabKeyFor(creature.value, ctx.chat._rootSourceName))
const rows = computed(() => ctx.chat.messagesByTab?.[tabKey.value] || [])
const meant = (named) => named || firstDesk(ctx.instance.value, creature.value)
/** The place used last; before that the browser, which is there at once. */
function likely() {
  const has = (place) => all.value.some((one) => one.creature === creature.value && one.place === place)
  return [lastPlaceOf(rows.value, meant), BROWSER].find(has) || ""
}
const place = ref(props.payload.place || likely())

/** The machine the creature runs on, while it is away. */
const away = computed(() => ctx.chat.machineAwayAt?.(tabKey.value) || "")
const path = computed(() => {
  if (away.value || !access.isOpen("screen")) return ""
  return screenPath(ctx.sessionId.value, creature.value, place.value)
})
const stream = useScreenStream(path)
const { link, places, screen, error } = stream

const shownPlace = computed(() => screen.value?.place || place.value || places.value[0] || "")
/** A server that does not tell which screens there are names those of the shown creature. */
const tabs = computed(() => {
  const screens = all.value.length ? all.value : places.value.map((id) => ({ creature: creature.value, place: id }))
  const several = new Set(screens.map((one) => one.creature)).size > 1
  return screens.map((one) => {
    const beside = screens.filter((other) => other.creature === one.creature && other !== one)
    const long = it(`computer.place.${one.place}`)
    const short = it(`computer.short.${one.place}`)
    const clear = beside.every((other) => it(`computer.short.${other.place}`) !== short)
    const where = clear ? short : long
    const label = several ? (beside.length ? `${one.creature} · ${where}` : one.creature) : where
    return { ...one, label, title: several ? `${one.creature} · ${long}` : long }
  })
})
const isShown = (tab) => tab.creature === creature.value && tab.place === shownPlace.value
function choose(tab) {
  creature.value = tab.creature
  place.value = tab.place
}

const kept = computed(() => (creature.value === props.payload.creature && place.value === (props.payload.place || "") ? (props.payload.kept ?? null) : null))

const homeNode = computed(() => {
  const home = creatures.value.find((c) => c.name === creature.value)?.home_node
  return home || ctx.instance.value?.home_node || "_host"
})
const mayChoose = computed(() => auth.mayChangeHost)
/** The call the creature works at this screen with now, which can be stopped here. */
const jobId = computed(() => Object.entries(ctx.chat.runningJobs || {}).find(([, job]) => job.tab === creature.value && worksAtScreen(job))?.[0] || "")
/** Whether its turn goes on that worked at this screen, also while it thinks between two calls. */
const working = computed(() => isCreatureBusy(ctx.chat, tabKey.value) && placesOfTurn(rows.value, meant).includes(shownPlace.value))

const blocked = computed(() => {
  if (!access.isOpen("screen")) return t("side.screen.limited")
  if (!creature.value) return t("side.screen.noCreature")
  return away.value ? it("machine.away", { machine: away.value }) : ""
})

watch(
  () => props.payload,
  () => {
    const { creature: wanted, place: where = "" } = props.payload
    if (!wanted || (wanted === creature.value && (!where || where === shownPlace.value))) return
    creature.value = known(wanted)
    place.value = where
  },
)
watch(names, () => {
  if (names.value.includes(creature.value)) return
  creature.value = known("")
  place.value = ""
})
// Back from the settings, where a place may have been chosen meanwhile.
watch(ctx.focused, (shown) => {
  if (shown && link.value === "none") stream.connect()
})
</script>
