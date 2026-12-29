<template>
  <div class="kt-tap kt-v2 kt-v2-canvas h-full flex flex-col overflow-hidden [@media(max-height:400px)]:overflow-y-auto" data-test="lab-touch">
    <!-- On a low screen all but the field for a new session scrolls. -->
    <TouchHeader root :pill="false">
      <template #title>
        <div class="flex-1 min-w-0 flex items-center gap-2 pl-3">
          <BrandMark :size="30" />
          <span class="flex-1 min-w-0 h-[26px] overflow-hidden flex flex-wrap"
            ><span class="w-0 h-[26px]" />
            <h1 class="text-[17px] leading-[26px] font-semibold whitespace-nowrap" data-test="lab-brand"><span class="text-[var(--kt-color-amber)]">Kohaku</span><span class="text-iolite dark:text-iolite-light">Terrarium</span></h1></span
          >
        </div>
      </template>
      <template #actions>
        <span class="relative shrink-0 flex"><SitePill class="!h-7 !px-2 !rounded-lg !text-[12px]" @click.stop="sitesOpen = !sitesOpen" /><SitePopover class="right-0 w-64" :open="sitesOpen" @close="sitesOpen = false" /></span>
        <button type="button" class="w-11 h-12 shrink-0 flex items-center justify-center rounded-xl text-warm-600 dark:text-warm-300 active:bg-warm-200/60 dark:active:bg-warm-800" :aria-label="t('touch.lab.search')" data-test="lab-search" @click="palette.openPalette()"><span class="i-carbon-search text-lg" /></button>
      </template>
    </TouchHeader>

    <PlaceLine v-if="!asksPlace()" class="shrink-0" />
    <p v-if="!ready" class="flex-1 m-0 p-4 text-[13px] text-warm-500 tabular-nums [text-wrap:balance]" data-test="lab-loading">{{ line }}</p>
    <div v-else class="flex-1 min-h-0 overflow-y-auto overscroll-contain [@media(max-height:400px)]:flex-none [@media(max-height:400px)]:overflow-visible">
      <div class="px-4 pt-3 empty:hidden"><LabRestoreBanner @restored="bench.live.refresh()" /></div>
      <div class="px-4 py-3 flex flex-col gap-2 empty:hidden"><NewerAppLine /><NewerPackagesLine /></div>
      <div class="px-4 py-3 flex flex-col gap-2 empty:hidden"><InstallsLine /><LabOffers /></div>
      <div v-if="sessions.length" class="px-4 py-3 empty:hidden"><ConnectLine /></div>
      <UpdateLine class="kt-v2-line w-full min-h-14 !px-4 border-b" />

      <EarlyRows v-if="!setupFirst" touch />
      <template v-if="open.length">
        <LabCap :title="t(items.length ? 'touch.lab.waiting' : 'question.list')" :count="openCount(open)" />
        <template v-for="item in open" :key="item.key">
          <CutOffRow v-if="item.cutOff" :item="item" :session="waiting.sessionName(item.sessionId)" @open="pickWaiting(item)" />
          <WaitingRow v-else :item="item" :session="waiting.sessionName(item.sessionId)" @click="pickWaiting(item)" />
        </template>
      </template>

      <template v-if="sessions.length">
        <LabCap :title="t('lab.running')" :count="sessions.length">
          <button type="button" :class="LINK" data-test="lab-graph" @click="tabs.openTab({ kind: 'graph', id: 'graph', label: t('touch.lab.graph') })"><span class="i-carbon-network-3" />{{ t("touch.lab.graph") }}</button>
        </LabCap>
        <SessionRow v-for="s in sessions" :key="s.id" :session="s" :digest="digests[s.id]" :row="rowOf(s.id)" :asks="asksOf(open, s.id)" :finished="waiting.finished.value[s.id] || 0" :current="columns === 2 && tabs.activeId === `attach:${s.id}`" @open="actions.openChat(s)" @more="moreId = s.id" />
      </template>
      <div v-else-if="!bench.loading.value" class="py-6 flex"><LabStart :starts="recent.starts.value" @new="$emit('new', $event)" /></div>
      <EarlyRows v-if="setupFirst" touch />

      <AwayRows :rows="recent.rows.value" />

      <LabProjects @open="openHistory($event.id)" @new="$emit('new', { pwd: $event.path, node: $event.node })"><slot name="projects" /></LabProjects>

      <LabCap v-if="!settled || saved.length || !recent.rows.value.length" :title="t('lab.recent')" />
      <p v-if="!settled || (!saved.length && !recent.rows.value.length)" class="m-0 px-4 pb-4 text-[13px] text-warm-500 tabular-nums [text-wrap:balance]">{{ recent.loading.value || !settled ? line : recent.error.value ? t("sessions.failedTitle") : recent.away?.value ? t("marks.count", { n: recent.away.value }) : t("sessions.noSaved") }}</p>
      <div v-for="r in settled ? saved : []" :key="r.key" class="kt-row kt-v2-line min-h-14 flex items-center border-b" :data-test="`lab-saved-${r.key}`">
        <button type="button" class="flex-1 min-w-0 min-h-14 pl-4 pr-2 py-2 text-left active:bg-warm-200/60 dark:active:bg-warm-800" @click="recent.view(r)">
          <span class="text-[15.5px] leading-[21px] text-warm-800 dark:text-warm-100 line-clamp-2 break-words" data-test="lab-saved-headline">{{ r.label }}</span>
          <span v-if="r.damage" class="block text-[13px] leading-[18px]" :class="r.damage === 'unreadable' ? 'text-coral-shadow dark:text-coral-light' : 'text-amber-shadow dark:text-amber-light'" data-test="lab-saved-damage">{{ t(`history.damage.${r.damage}`) }}</span>
          <span v-else-if="recentUnder(r)" class="block truncate text-[13px] leading-[18px] text-warm-600 dark:text-warm-400" data-test="lab-saved-asked">{{ recentUnder(r) }}</span>
          <span class="block truncate text-[13px] leading-[18px] text-warm-600 dark:text-warm-400">{{ savedLine(r) }}</span>
          <span v-if="recent.resuming.value === r.key && resumeNote(t, r.key)" class="block text-[13px] leading-[18px] text-warm-600 dark:text-warm-400" role="status" data-test="lab-resume-note">{{ resumeNote(t, r.key) }}</span>
        </button>
        <button v-if="r.damage !== 'unreadable'" type="button" class="shrink-0 min-h-11 px-4 text-sm whitespace-nowrap text-iolite dark:text-iolite-light" :class="recent.resuming.value && recent.resuming.value !== r.key ? 'opacity-50' : ''" :disabled="!!recent.resuming.value" :aria-label="`${t('common.resume')}: ${r.label}`" data-test="lab-resume" @click="recent.resume(r)">{{ recent.resuming.value === r.key ? resumeLabel(t, recent.resuming.value) : t("common.resume") }}</button>
      </div>
      <button v-if="settled && (recent.rows.value.length || recent.away?.value)" type="button" class="kt-v2-line w-full min-h-14 flex items-center gap-3 px-4 border-x-0 border-t-0 border-b text-left active:bg-warm-200/60 dark:active:bg-warm-800" data-test="lab-all" @click="openHistory('')">
        <span class="i-carbon-recently-viewed text-[17px] text-warm-500 shrink-0" />
        <span class="flex-1 min-w-0 text-[15.5px] text-warm-800 dark:text-warm-100">{{ t("lab.history.openAll") }}</span>
        <span class="font-mono text-[13px] text-warm-500">{{ recent.total.value }}</span>
        <span class="i-carbon-chevron-right text-warm-400 shrink-0" />
      </button>

      <LabCap v-if="extensionGroups.length" :title="t('touch.lab.more')" />
      <component :is="group.component" v-for="group in extensionGroups" :key="group.id" :data-rail-group="group.id" />
      <LabCostLine touch class="px-4 pt-4" />
      <div class="h-3" />
    </div>

    <footer class="kt-v2-chrome kt-v2-edge shrink-0 border-t px-4 py-2 [@media(max-height:400px)]:sticky [@media(max-height:400px)]:bottom-0 [@media(max-height:400px)]:z-1 [@media(max-height:400px)]:mt-auto">
      <button type="button" class="kt-v2-edge kt-v2-card w-full h-[50px] !rounded-[14px] border pl-4 pr-1 flex items-center gap-2.5 text-left text-[15.5px] text-warm-600 dark:text-warm-400" data-test="lab-new" data-control="session.new" @click="$emit('new', null)">
        <span class="flex-1 min-w-0 leading-snug line-clamp-2">{{ t("touch.lab.start") }}</span>
        <span class="w-10 h-10 shrink-0 rounded-[10px] bg-iolite text-white flex items-center justify-center"><span class="i-carbon-add-large" /></span>
      </button>
    </footer>

    <PromptSheet v-if="reading" :key="reading.key" :item="reading" :session="waiting.sessionName(reading.sessionId)" @close="readingKey = ''" @back="readingKey = ''" @answer="(id, values) => waiting.answer(reading, id, values) && (readingKey = '')" />
    <SessionSheet v-if="more" :session="more" :digest="digests[more.id] || null" @close="moreId = null" @open="actions.openChat(more)" @stop="actions.stop(more)" />
  </div>
</template>

<script setup>
import { computed, inject, onBeforeUnmount, onMounted, ref } from "vue"

import UpdateLine from "@/features/update/UpdateLine.vue"
import SitePill from "@/features/cluster/SitePill.vue"
import PlaceLine from "@/features/accounts/hosts/places/PlaceLine.vue"
import SitePopover from "@/features/cluster/SitePopover.vue"
import NewerPackagesLine from "@/features/catalog/newer/NewerPackagesLine.vue"
import NewerAppLine from "@/features/update/NewerAppLine.vue"
import LabRestoreBanner from "@/features/lab/LabRestoreBanner.vue"
import { useUsedOrder } from "@/features/lab/composables/useUsedOrder"
import { recentUnder } from "@/features/history/list/touch/recentRow"
import AwayRows from "@/features/lab/touch/AwayRows.vue"
import { LabCostLine } from "@/features/lab/cost/lazyCostLine"
import LabCap from "@/features/lab/touch/LabCap.vue"
import LabProjects from "@/features/lab/touch/LabProjects.vue"
import SessionRow from "@/features/lab/touch/SessionRow.vue"
import SessionSheet from "@/features/lab/touch/SessionSheet.vue"
import { asksOf } from "@/state/waiting/asks"
import ConnectLine from "@/features/setup/ConnectLine.vue"
import LabStart from "@/features/lab/shared/LabStart.vue"
import { asksPlace, startsWithSetup } from "@/features/setup/way"
import InstallsLine from "@/features/setup/installs/InstallsLine.vue"
import LabOffers from "@/features/setup/offers/LabOffers.vue"
import BrandMark from "@/design/marks/BrandMark.vue"
import { machineText, whenLabel } from "@/state/sessions/saved/historyRows"
import { statusText } from "@/features/history/list/statusText"
import { standingOf } from "@/features/history/list/touch/rowParts"
import { useIndexReading } from "@/state/sessions/saved/useIndexReading"
import { useProjectsStore } from "@/state/sessions/projects/projects"
import TouchHeader from "@/features/phone/TouchHeader.vue"
import { GO } from "@/features/phone/inList"
import CutOffRow from "@/features/waiting/CutOffRow.vue"
import PromptSheet from "@/features/waiting/PromptSheet.vue"
import WaitingRow from "@/features/waiting/WaitingRow.vue"
import { approvalOf } from "@/state/waiting/approval"
import { openCount } from "@/features/waiting/model"
import { useWaiting } from "@/features/waiting/useWaiting"
import { useShellKind } from "@/platform/device/useShellKind"
import EarlyRows from "@/features/lab/shared/EarlyRows.vue"
import { useClusterStore } from "@/state/machines/cluster"
import { useConversationsStore } from "@/state/sessions/conversations"
import { usePaletteStore } from "@/state/palette/palette"
import { railGroups } from "@/state/tabs/tabKindRegistry"
import { useTabsStore } from "@/state/tabs/tabs"
import { useI18n } from "@/platform/i18n/i18n"
import { resumeLabel, resumeNote } from "@/platform/api/resumeProgress"

/**
 * The Lab on a phone, one column in the order things need the user: where KT runs, the way
 * to a model while there is none, what waits for a decision, what runs, the machines that are
 * away, the projects used last, a few sessions saved lately, each with the way to all of them,
 * then package groups. A running row opens its conversation and, held, its details; the bar at
 * the bottom starts a session. The name in the title bar shows whole or not at all; the bar has
 * no pill, as what waits stands first on this page.
 */
const props = defineProps({
  bench: { type: Object, required: true },
  recent: { type: Object, required: true },
  actions: { type: Object, required: true },
})
defineEmits(["new"])

const LINK = "ml-auto shrink-0 h-11 px-2 rounded-lg flex items-center gap-1 text-[13px] font-medium whitespace-nowrap text-iolite dark:text-iolite-light"

const SAVED_SHOWN = 5

const { t } = useI18n()
const { columns } = useShellKind()
const tabs = useTabsStore()
const palette = usePaletteStore()
const conversations = useConversationsStore()
const cluster = useClusterStore()
const projects = useProjectsStore()
const waiting = useWaiting()
const go = inject(GO, tabs.openTab)

const rowOf = (id) => conversations.liveRows.find((row) => row.runtime_id === id) || null

// Nothing that needs a model stands above the way to one.
const setupFirst = computed(() => !sessions.value.length && startsWithSetup())

const items = waiting.items
const open = waiting.all
// Who waits stands above the sessions: shown later, it would move them under a finger.
const ready = computed(() => conversations.runningKnown || conversations.rows.length > 0)
// The same for the sessions below the projects.
const settled = computed(() => projects.loaded || !!projects.error)
// Asked for together with the sessions, since the list waits for both.
onMounted(() => projects.startPolling())
onBeforeUnmount(() => projects.stopPolling())
const { line } = useIndexReading(() => !ready.value || !settled.value || props.recent.loading.value)
const sitesOpen = ref(false)
const moreId = ref(null)
const readingKey = ref("")
const reading = computed(() => items.value.find((item) => item.key === readingKey.value) || null)
const sessions = useUsedOrder(
  () => props.bench.early.value,
  (s) => rowOf(s.id)?.last_active,
)
const digests = computed(() => props.bench.digests.value)
const more = computed(() => sessions.value.find((s) => s.id === moreId.value) || null)
// A session that runs, or whose machine is away, is in the lists above.
/** Whether the session is listed under its machine, which is away. */
function isUnderItsMachine(row) {
  const machine = cluster.awayOf(row.key)
  return Boolean(machine && !machine.returning)
}
const saved = computed(() => props.recent.rows.value.filter((r) => !r.live && !isUnderItsMachine(r)).slice(0, SAVED_SHOWN))
const extensionGroups = computed(() => [...railGroups.entries()].map(([id, group]) => ({ id, ...group })).sort((a, b) => a.order - b.order))

/** Every saved session, or those of one project. */
const openHistory = (project) => go({ kind: "saved-sessions", id: "saved-sessions", project })

/** Under a saved session: its machine when that is another one, where it stands or comes from, and when it was last active. */
function savedLine(r) {
  const waits = r.notBack?.length || ["away", "coming"].includes(r.status)
  const state = r.status === "elsewhere" ? statusText(r, t) : waits ? t(standingOf(r).text) : ""
  const origin = r.keptFrom ? t("machine.copy.chip", { machine: r.keptFrom }) : ""
  return [machineText(r, t), state, origin, whenLabel(r.lastActive, t)].filter(Boolean).join(" · ")
}

/** A long call is read here; anything else is answered where it was asked. */
function pickWaiting(item) {
  if (approvalOf(item.message)?.long) readingKey.value = item.key
  else waiting.show(item)
}
</script>
