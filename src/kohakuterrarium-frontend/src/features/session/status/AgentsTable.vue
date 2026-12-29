<template>
  <StatusSection id="agents" :title="t('status.agents')" icon="i-carbon-bot" :count="rows.length" :empty="!rows.length" :loading="rosterPending(ctx.instance.value)" :empty-label="t('status.none.agents')">
    <div v-if="error" class="px-4 py-2 kt-text-caption text-coral">{{ error }}</div>
    <div v-if="isCompact" data-test="status-agents-phone">
      <button v-for="row in rows" :key="row.name" type="button" class="kt-v2-line border-x-0 border-t-0 w-full min-h-14 flex items-center gap-3 px-4 py-2 border-b last:border-b-0 text-left active:bg-warm-200/60 dark:active:bg-warm-800" :data-test="`status-agent-${row.name}`" @click="ctx.openSheet('agent', { name: row.name })">
        <span aria-hidden="true" class="contents"><CreatureMark :state="row.state" /></span>
        <span class="flex-1 min-w-0">
          <span class="flex items-center gap-1.5 min-w-0">
            <span class="truncate kt-text-body font-medium" :class="row.status === 'away' ? 'text-warm-500' : 'text-warm-800 dark:text-warm-100'">{{ row.name }}</span>
            <span v-if="row.privileged" class="i-carbon-security text-iolite shrink-0" />
            <GuestMark v-if="row.guest" />
            <span v-if="row.status !== 'running'" class="px-1.5 rounded bg-warm-100 dark:bg-warm-800 kt-text-micro text-warm-500" :class="row.status === 'away' ? 'min-w-0 truncate' : 'shrink-0'">{{ stateText(row, row.status) }}</span>
          </span>
          <span class="flex items-center gap-2 min-w-0 kt-text-caption text-warm-500">
            <span class="truncate font-mono">{{ row.guest ? it("guests.mark") : nameOfModel(row.model) || "—" }}</span>
            <span class="shrink-0 font-mono">{{ formatTokens(row.tokens) }}</span>
          </span>
        </span>
        <span class="i-carbon-chevron-right text-warm-400 shrink-0" />
      </button>
    </div>
    <table v-else class="w-full kt-text-body whitespace-nowrap">
      <thead class="kt-text-caption text-warm-400 text-left">
        <tr class="border-b kt-v2-line">
          <th class="font-medium px-4 py-2">{{ t("status.col.name") }}</th>
          <th class="font-medium px-2 py-2">{{ t("status.col.status") }}</th>
          <th class="font-medium px-2 py-2 w-64 narrow:hidden">{{ t("status.col.model") }}</th>
          <th class="font-medium px-2 py-2 text-right narrow:hidden">{{ t("status.col.tokens") }}</th>
          <th class="font-medium px-2 py-2 tight:hidden">{{ t("status.col.job") }}</th>
          <th class="px-4 py-2" />
        </tr>
      </thead>
      <tbody>
        <template v-for="row in rows" :key="row.name">
          <tr class="border-b last:border-b-0 kt-v2-line hover:bg-warm-50 dark:hover:bg-warm-800/40" :data-test="`status-agent-${row.name}`">
            <td class="px-4 py-1.5 w-full max-w-0 min-w-32">
              <div class="flex items-center gap-2 min-w-0">
                <span class="w-3.5 shrink-0 flex justify-center kt-text-body"><CreatureMark :state="row.state" /></span>
                <span class="font-medium truncate" :class="row.status === 'away' ? 'text-warm-500' : 'text-warm-800 dark:text-warm-100'">{{ row.name }}</span>
                <span v-if="row.privileged" class="i-carbon-security text-iolite shrink-0" />
                <GuestMark v-if="row.guest" />
                <SiteChip :node-id="row.homeNode" />
              </div>
              <div class="hidden narrow:flex pl-5.5 items-center gap-1 min-w-0 kt-text-caption font-mono text-warm-500">
                <ModelPill v-if="hasChoice(row)" class="is-quiet kt-tap-around" v-bind="pillOf(row)" :data-test="`status-model-narrow-${row.name}`" @click="panel.show(row.key)" />
                <span v-else class="truncate">{{ row.guest ? it("guests.mark") : nameOfModel(row.model) || "—" }}</span>
                <span class="shrink-0">· {{ formatTokens(row.tokens) }}</span>
              </div>
            </td>
            <td class="px-2 py-1.5">
              <span class="px-1.5 py-0.5 rounded inline-block kt-text-caption" :class="[STATE_TONE[row.state], row.absence.notBack ? 'whitespace-nowrap' : '']">{{ stateText(row, row.state) }}</span>
            </td>
            <td class="px-2 py-1.5 narrow:hidden">
              <span v-if="row.guest" class="text-warm-500">{{ it("guests.mark") }}</span>
              <div v-else-if="hasChoice(row)" class="w-60 flex"><ModelPill v-bind="pillOf(row)" :data-test="`status-model-${row.name}`" @click="panel.show(row.key)" /></div>
              <span v-else class="font-mono kt-text-caption text-warm-500 truncate">{{ nameOfModel(row.model) || "—" }}</span>
            </td>
            <td class="kt-text-caption px-2 py-1.5 narrow:hidden text-right font-mono text-warm-600 dark:text-warm-300">{{ formatTokens(row.tokens) }}</td>
            <td class="px-2 py-1.5 tight:hidden">
              <span v-if="row.job" class="inline-flex items-center gap-1 text-warm-600 dark:text-warm-300"><span class="i-carbon-circle-dash animate-spin text-aquamarine" />{{ row.job.name }}</span>
              <span v-else class="text-warm-300 dark:text-warm-600">—</span>
            </td>
            <td class="px-4 py-1.5">
              <div class="flex items-center justify-end gap-1.5">
                <button v-if="row.action === 'stop'" class="kt-v2-b px-2 py-0.5 rounded border border-coral/30 text-coral hover:bg-coral/10 disabled:opacity-50" :disabled="!!busy[row.name]" :aria-label="`${t('status.stop')}: ${row.name}`" @click="lifecycle(row, 'stop')">{{ t("status.stop") }}</button>
                <button v-else-if="row.action === 'start'" class="kt-v2-b px-2 py-0.5 rounded border border-aquamarine/40 text-aquamarine-shadow dark:text-aquamarine-light hover:bg-aquamarine/10 disabled:opacity-50" :disabled="!!busy[row.name]" :aria-label="`${t('status.start')}: ${row.name}`" @click="lifecycle(row, 'start')">{{ t("status.start") }}</button>
                <button class="px-2 py-0.5 rounded border kt-v2-edge text-warm-700 dark:text-warm-200 hover:text-iolite hover:border-iolite/40" :aria-label="`${t('status.openChat')}: ${row.name}`" @click="openChat(row.key)">{{ t("status.openChat") }}</button>
                <button v-if="creatureOf(row)?.bud_of && ctx.canBecomeTwo(creatureOf(row))" :class="QUIET" :title="it('budding.giveBack', { of: creatureOf(row).bud_of.name })" :aria-label="`${it('budding.giveBack', { of: creatureOf(row).bud_of.name })}: ${row.name}`" :data-test="`status-give-back-${row.name}`" @click="giveBack(ctx.sessionId.value, creatureOf(row))"><span class="i-carbon-reply block" /></button>
                <button v-if="ctx.canBecomeTwo(creatureOf(row))" :class="QUIET" :title="it('budding.menu')" :aria-label="`${it('budding.menu')}: ${row.name}`" :data-test="`status-bud-${row.name}`" @click="ctx.becomeTwo(creatureOf(row))"><span class="i-carbon-sprout block" /></button>
                <button v-if="rows.length > 1 && !row.absence.notBack" class="px-1.5 py-1 rounded text-warm-400 hover:text-coral" :title="it('graph.action.removeCreature')" :aria-label="it('graph.confirm.removeCreature', { name: row.name })" :data-test="`status-remove-${row.name}`" @click="removing = removing === row.id ? '' : row.id"><span class="i-carbon-trash-can block" /></button>
              </div>
            </td>
          </tr>
          <tr v-if="row.absence.notBack" class="border-b last:border-b-0 kt-v2-line">
            <td colspan="6" class="px-4 py-2"><ReturnFailed :failed="row.absence.notBack" @done="ctx.refresh()" /></td>
          </tr>
          <tr v-if="removing === row.id" class="border-b last:border-b-0 kt-v2-line">
            <td colspan="6" class="px-4 py-2 whitespace-normal"><RemoveCreature class="max-w-lg ml-auto" :creature-id="row.id" @close="closeRemoval" /></td>
          </tr>
        </template>
      </tbody>
    </table>
    <CreatureModelPanel v-if="rows.some((row) => row.key === panel.of.value)" v-model:open="panel.open.value" :tab="panel.of.value" />
    <LeftCreatures />
  </StatusSection>
</template>

<script setup>
import { computed, reactive, ref } from "vue"

import SiteChip from "@/features/cluster/SiteChip.vue"
import ReturnFailed from "@/features/cluster/away/ReturnFailed.vue"
import { useMachineTexts } from "@/state/machines/useMachineTexts"
import { useWaitingToast } from "@/features/cluster/away/useWaitingToast"
import { useGiveBack } from "@/features/budding/useGiveBack"
import CreatureMark from "@/design/marks/CreatureMark.vue"
import GuestMark from "@/design/marks/GuestMark.vue"
import { useSessionV2 } from "@/features/session/model/sessionContext"
import { rosterPending } from "@/state/sessions/members/creatures"
import { agentRows, STATE_TONE } from "@/features/session/model/status/statusModel"
import { formatTokens } from "@/platform/cost/usage"
import { useV2T } from "@/platform/i18n/sessionTexts"
import { useSavedModels } from "@/features/models/inventory/useModelInventory"
import { modelName } from "@/features/models/inventory/modelName"
import ModelPill from "@/features/models/named/ModelPill.vue"
import { usePanelOfRows } from "@/features/models/switcher/usePanelOfRows"
import CreatureModelPanel from "@/features/session/models/CreatureModelPanel.vue"
import LeftCreatures from "@/features/session/status/LeftCreatures.vue"
import RemoveCreature from "@/features/session/status/RemoveCreature.vue"
import StatusSection from "@/features/session/status/StatusSection.vue"
import { useDensity } from "@/platform/device/useDensity"
import { terrariumAPI } from "@/platform/api/api"
import { useI18n } from "@/platform/i18n/i18n"
import { useWhileShown } from "@/platform/time/useWhileShown"

/**
 * Every creature of the session: status, model with its options (switchable), tokens,
 * current job, start/stop, becoming two, removal and a jump to its chat. On phones each creature
 * is a row that opens its agent sheet. Those that left follow, folded.
 */
const ctx = useSessionV2()
const t = useV2T()
const { t: it } = useI18n()
const giveBack = useGiveBack()
const { models, revalidateIfStale } = useSavedModels()
const nameOfModel = (selector) => modelName(selector, models.value)
const sayWhatWaits = useWaitingToast()
const { absentLine } = useMachineTexts()
const stateText = (row, state) => {
  if (state === "away") return absentLine(row.absence)
  return state === "outage" ? it("outage.state") : t(`status.state.${state}`)
}
const { isCompact } = useDensity()
const chat = ctx.chat
const QUIET = "px-1.5 py-1 rounded text-warm-400 hover:text-iolite"
const creatureOf = (row) => ctx.instance.value?.creatures?.find((one) => one.name === row.name)

const busy = reactive({})
const error = ref("")
// The creature whose removal is asked about, by id.
const removing = ref("")

const rows = computed(() =>
  agentRows(ctx.instance.value, {
    tokenUsage: chat.tokenUsage,
    runningJobs: chat.runningJobs,
    modelByTab: chat.modelByTab,
    processing: chat.processingByTab,
    outages: chat.outageByTab,
    rootName: chat._rootSourceName,
  }),
)

useWhileShown(revalidateIfStale)

// One panel for all rows, there from the first time that it is asked for.
const panel = usePanelOfRows()
const hasChoice = (row) => !row.guest && row.status !== "away"
const pillOf = (row) => ({ selector: row.model, models: models.value, whose: row.name, open: panel.isOpen(row.key) })

const refresh = () => ctx.refresh()

function closeRemoval() {
  removing.value = ""
  void refresh()
}

async function lifecycle(row, verb) {
  if (busy[row.name]) return
  busy[row.name] = true
  error.value = ""
  try {
    if (verb === "start") await terrariumAPI.startCreature(ctx.sessionId.value, row.name)
    else sayWhatWaits((await terrariumAPI.stopCreature(ctx.sessionId.value, row.name))?.waiting, "machine.stoppedLater")
    await refresh()
  } catch (err) {
    error.value = err?.response?.data?.detail || err?.message || String(err)
  } finally {
    busy[row.name] = false
  }
}

function openChat(key) {
  chat.openTab(key)
  ctx.setTab("chat")
}
</script>

<style scoped>
.model-pill {
  min-width: 0;
  max-width: 100%;
  min-height: 1.5rem;
  padding-block: 0;
}
.model-pill :deep(.model-pill-options) {
  display: none;
}
.model-pill :deep(.model-pill-options-short) {
  display: inline;
  flex-shrink: 0;
  max-width: 50%;
  overflow: hidden;
  text-overflow: ellipsis;
}
.model-pill.is-quiet {
  min-height: 0;
  padding: 0;
  gap: 0.25rem;
  border: 0;
  background: transparent;
}
.model-pill.is-quiet:hover {
  color: var(--kc-text);
}
</style>
