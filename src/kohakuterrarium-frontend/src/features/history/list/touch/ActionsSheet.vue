<template>
  <AppSheet :title="headline" test-id="history-actions-sheet" @close="$emit('close')">
    <div class="px-4 pt-2.5 pb-3.5 flex flex-col gap-3">
      <div class="text-[13px] leading-[19px] text-warm-600 dark:text-warm-400 [overflow-wrap:anywhere]" data-test="history-about">
        <p v-for="line in about" :key="line" class="m-0">{{ line }}</p>
      </div>
      <ReturnFailed v-for="why in row.notBack" :key="why.path" touch :failed="why" @done="$emit('read')">
        <p v-if="why.who" class="m-0 text-[13px] leading-[19px] font-medium text-warm-800 dark:text-warm-100">{{ why.who }}</p>
      </ReturnFailed>
      <p v-if="note" class="m-0 text-[13px] leading-[19px] text-warm-700 dark:text-warm-200" data-test="history-note">{{ note }}</p>
      <dl v-if="row.lastUser || row.lastReply" class="kt-v2-canvas m-0 px-3 py-2 rounded-[10px] flex flex-col gap-1 text-[13.5px] leading-[19px] text-warm-800 dark:text-warm-100" data-test="history-last">
        <div v-if="row.lastUser" class="line-clamp-2 [overflow-wrap:anywhere]">
          <dt class="inline mr-1.5 font-medium text-warm-600 dark:text-warm-400">{{ row.lastUserBy || t("chat.you") }}</dt>
          <dd class="inline m-0">{{ plainLine(row.lastUser) }}</dd>
        </div>
        <div v-if="row.lastReply" class="line-clamp-2 [overflow-wrap:anywhere]">
          <dt class="inline mr-1.5 font-medium text-warm-600 dark:text-warm-400">{{ t("history.reply") }}</dt>
          <dd class="inline m-0">{{ plainLine(row.lastReply) }}</dd>
        </div>
      </dl>
      <button v-if="row.damage !== 'unreadable'" type="button" class="w-full min-h-12 px-4 py-1.5 rounded-xl border-0 bg-iolite text-white active:bg-iolite-shadow flex items-center justify-center gap-2 text-[15.5px] font-semibold" :disabled="busy" data-test="history-resume" @click="$emit('act', 'resume')"><span :class="busy ? 'i-carbon-circle-dash animate-spin' : row.live ? 'i-carbon-chat' : 'i-carbon-play'" />{{ busy ? resumeLabel(t, row.key) : t(row.live ? "common.open" : "common.resume") }}</button>
    </div>
    <button v-for="entry in entries" :key="entry.id" type="button" :class="[SHEET_ROW, entry.red ? '!text-coral-shadow dark:!text-coral-light' : '']" :disabled="busy" :data-control="{ delete: 'history.delete', give: 'history.give' }[entry.id]" :data-test="`history-act-${entry.id}`" @click="$emit('act', entry.id)"><span :class="[SHEET_ICON, entry.icon, entry.red ? '!text-coral' : '']" />{{ t(entry.text) }}</button>
  </AppSheet>
</template>

<script setup>
import { computed } from "vue"

import AppSheet from "@/design/sheet/AppSheet.vue"
import { canGive } from "@/features/accounts/giving/giveCopy"
import { plainLine } from "@/features/chat/message/plainText"
import ReturnFailed from "@/features/cluster/away/ReturnFailed.vue"
import { EXPORTS } from "@/features/history/list/exports"
import { markEntries } from "@/features/history/list/markEntries"
import { SHEET_ICON, SHEET_ROW } from "@/features/history/list/touch/look"
import { machineText } from "@/features/history/list/historyRows"
import { momentLabel } from "@/features/cluster/away/useMachineTexts"
import { recentHeadline, recentTitle } from "@/features/lab/model/recentRow"
import { resumeLabel } from "@/platform/api/resumeProgress"
import { machineName } from "@/features/cluster/machineName"
import { useI18n } from "@/platform/i18n/i18n"

/**
 * One saved session opened from its row on a touch screen: what it is, how it ended,
 * its last exchange, and everything that can be done with it as `act` with the entry's
 * name; of a damaged one its file, its marks and its deletion. `read` asks for the list again.
 * `takeover` says what resuming it elsewhere means.
 */
const props = defineProps({
  row: { type: Object, required: true },
  takeover: { type: String, default: "" },
  busy: { type: Boolean, default: false },
})
defineEmits(["close", "act", "read"])

const HINTS = ["crashed", "shutdown", "coming", "away", "elsewhere"]

const { t, locale } = useI18n()
const headline = computed(() => recentHeadline(props.row))
const about = computed(() => {
  const { row } = props
  const what = [recentTitle(row), !row.studio && row.recipe, row.agents > 1 && t("sessions.agentCount", { count: row.agents }), row.turns && t("lab.history.turns", { n: row.turns })]
  const where = [row.projectName || (!row.studio && row.pwd), machineText(row, t), row.lastActive && momentLabel(row.lastActive, locale.value)]
  const from = [row.keptFrom ? t("machine.copy.chip", { machine: row.keptFrom }) : row.forkedFrom && t("lab.history.fork"), row.forks && t("lab.history.forks", { n: row.forks }), row.gemId && "Gems", row.studio && t(`history.studio.${row.studio.part}`, { name: row.studio.creature }), row.startedBy && t("symbionts.startedBy", { name: row.startedBy }), row.givenBy && t("give.from", { name: row.givenBy }), row.migratedFrom && t("lab.history.migrated")]
  return [what, where, from].map((line) => [...new Set(line.filter(Boolean))].join(" · ")).filter(Boolean)
})
const note = computed(() => {
  if (props.row.damage) return t(`history.damage.${props.row.damage}`)
  if (props.takeover) return props.takeover
  const { live, status } = props.row
  return !live && HINTS.includes(status) ? t(`lab.history.status.${status}Hint`) : ""
})
const DELETE = { id: "delete", icon: "i-carbon-trash-can", text: "common.delete", red: true }
const DOWNLOAD = { id: "download", icon: "i-carbon-download", text: "history.damage.download" }
const entries = computed(() => (props.row.damage ? [DOWNLOAD, ...markEntries(props.row), DELETE] : [{ id: "view", icon: "i-carbon-view", text: props.row.live ? "common.view" : "history.read" }, { id: "resumeInspector", icon: "i-carbon-radar", text: props.row.live ? "lab.history.openInspector" : "lab.history.resumeInspector" }, ...markEntries(props.row), { id: "rename", icon: "i-carbon-edit", text: "lab.history.rename" }, { id: "editSummary", icon: "i-carbon-text-short-paragraph", text: "lab.history.editSummary" }, { id: "regenerate", icon: "i-carbon-magic-wand", text: "lab.history.regenerate" }, props.row.hasVectorIndex ? { id: "rebuildEmbeddings", icon: "i-carbon-machine-learning-model", text: "sessions.rebuildEmbeddings" } : { id: "buildEmbeddings", icon: "i-carbon-machine-learning-model", text: "sessions.buildEmbeddings" }, ...EXPORTS, canGive() && { id: "give", icon: "i-carbon-share", text: "give.action" }, DELETE].filter(Boolean)))
</script>
