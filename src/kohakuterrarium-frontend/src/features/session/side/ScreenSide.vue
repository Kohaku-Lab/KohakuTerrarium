<template>
  <div class="h-full flex flex-col min-h-0" data-test="v2-side-screen">
    <div class="shrink-0 flex items-center gap-2 px-3 py-1 min-h-9 border-b kt-v2-line kt-text-caption text-warm-500">
      <el-select v-if="names.length > 1" v-model="creature" size="small" class="!w-36" :teleported="true" :aria-label="t('side.screen.creature')">
        <el-option v-for="name in names" :key="name" :label="name" :value="name" />
      </el-select>
      <span v-else class="font-medium text-warm-700 dark:text-warm-200">{{ creature }}</span>
      <el-select v-if="places.length > 1" :model-value="screen?.place || place" size="small" class="!w-44" :teleported="true" :aria-label="t('side.screen.place')" @update:model-value="place = $event">
        <el-option v-for="id in places" :key="id" :label="it(`computer.place.${id}`)" :value="id" />
      </el-select>
      <SiteChip :node-id="homeNode" />
      <span class="flex-1" />
      <template v-if="picture">
        <KButton v-if="held && isCompact" size="sm" icon="i-carbon-keyboard" :aria-label="t('side.screen.keyboard')" @click="viewEl?.focus()" />
        <KButton size="sm" :variant="held ? 'primary' : 'secondary'" :data-action="held ? 'give-back' : 'take'" @click="send({ type: held ? 'give_back' : 'take' })">{{ t(held ? "side.screen.giveBack" : "side.screen.take") }}</KButton>
      </template>
    </div>
    <WorkWindowLine v-if="picture && screen.window" :title="screen.window.title" :users="screen.window.users" :job-id="jobId" class="shrink-0 px-3 py-1 border-b kt-v2-line" />
    <div v-if="held" class="shrink-0 flex items-center gap-2 px-3 py-1.5 kt-text-caption bg-amber/10 text-amber-shadow dark:text-amber-light" role="status" data-test="screen-held">
      <span class="flex-1 min-w-0">{{ heldText }}</span>
      <KButton v-if="screen.returns_in != null" size="sm" data-action="keep" @click="send({ type: 'keep' })">{{ t("side.screen.keep") }}</KButton>
    </div>
    <p v-if="missed" class="shrink-0 m-0 px-3 py-1.5 kt-text-caption bg-coral/10 text-coral-shadow dark:text-coral-light" role="alert" data-test="screen-missed">{{ t(`side.screen.${missed}`) }}</p>
    <ScreenView v-if="picture" ref="viewEl" :picture="picture" :size="screen.size" :held="held" :label="t('side.screen.keyboard')" @step="send({ type: 'input', step: $event })" />
    <div v-else class="flex-1 flex flex-col items-center justify-center gap-3 px-6 text-center kt-text-caption text-warm-500">
      <span class="i-carbon-screen text-2xl text-warm-400" />
      <p class="m-0 max-w-72" data-test="screen-said">{{ said }}</p>
      <p v-if="error" class="m-0 max-w-96 break-words text-coral" role="alert">{{ error }}</p>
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
import { useV2T } from "@/features/session/model/v2Strings"
import { focusedCreature } from "@/features/session/model/widgets/widgetData"
import ScreenView from "@/features/session/side/screen/ScreenView.vue"
import { useScreenStream } from "@/features/session/side/screen/useScreenStream"
import { openSettingsSection } from "@/features/settings/store/settingsNav"
import { useDensity } from "@/platform/device/useDensity"
import { useAccessStore } from "@/platform/hosts/access"
import { useAuthStore } from "@/platform/hosts/auth"
import { useI18n } from "@/platform/i18n/i18n"

/** The screen a creature works at, live beside the chat; the user can take mouse and keyboard and give them back. */
const props = defineProps({ payload: { type: Object, default: () => ({}) } })

const ctx = useSessionV2()
const t = useV2T()
const { t: it } = useI18n()
const access = useAccessStore()
const auth = useAuthStore()
const { isCompact } = useDensity()
const viewEl = ref(null)

const creatures = computed(() => (ctx.instance.value?.creatures || []).filter((c) => c?.name))
const names = computed(() => creatures.value.map((c) => c.name))
const wanted = () => props.payload.creature || focusedCreature(ctx.instance.value, ctx.chat.activeTab, ctx.chat._rootSourceName)
const known = (name) => (names.value.includes(name) ? name : names.value[0] || "")
const creature = ref(known(wanted()))
const place = ref("")

/** The machine the creature runs on, while it is away. */
const away = computed(() => ctx.chat.machineAwayAt?.(tabKeyFor(creature.value, ctx.chat._rootSourceName)) || "")
const path = computed(() => {
  const sid = ctx.sessionId.value
  if (!sid || !creature.value || away.value || !access.isOpen("screen")) return ""
  const query = place.value ? `?place=${encodeURIComponent(place.value)}` : ""
  return `/ws/sessions/${encodeURIComponent(sid)}/creatures/${encodeURIComponent(creature.value)}/screen${query}`
})
const { link, places, screen, picture, error, missed, send, connect } = useScreenStream(path)

const homeNode = computed(() => {
  const home = creatures.value.find((c) => c.name === creature.value)?.home_node
  return home || ctx.instance.value?.home_node || "_host"
})
const mayChoose = computed(() => auth.mayChangeHost)
const held = computed(() => screen.value?.holder === "user")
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
    if (props.payload.creature) creature.value = known(props.payload.creature)
  },
)
watch(names, () => (creature.value = known(creature.value)))
watch(creature, () => (place.value = ""))
// Back from the settings, where a place may have been chosen meanwhile.
watch(ctx.focused, (shown) => {
  if (shown && link.value === "none") connect()
})
</script>
