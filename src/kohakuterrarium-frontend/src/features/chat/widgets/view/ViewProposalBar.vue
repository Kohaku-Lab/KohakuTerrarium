<template>
  <!-- The creature's pending proposal for one view, the confirmed change with its Undo, or why a change was undone. -->
  <div v-if="proposal || undoable || view.notice" class="card px-3 py-2 flex flex-col gap-1.5 kt-text-caption" role="status" data-test="view-proposal">
    <div v-if="proposal" class="flex flex-wrap items-center gap-2">
      <div :class="ASKS_SIGN" />
      <span class="font-medium">{{ proposal.title }}:</span>
      <span class="font-mono">{{ proposal.from }} → {{ proposal.to }}</span>
      <span class="flex-1" />
      <button class="px-2 py-0.5 rounded border kt-text-caption border-iolite bg-iolite/10 text-iolite hover:bg-iolite/20" data-test="view-proposal-apply" @click="applyProposal(view)">{{ t("viewProposal.apply") }}</button>
      <button class="px-2 py-0.5 rounded border kt-text-caption border-warm-300 dark:border-warm-700 text-warm-500 hover:text-warm-700" data-test="view-proposal-cancel" @click="cancelProposal(view)">{{ t("common.cancel") }}</button>
    </div>
    <div v-if="undoable" class="flex flex-wrap items-center gap-2">
      <div class="i-carbon-checkmark text-sage" />
      <span class="text-warm-500">{{ t("viewProposal.applied") }}</span>
      <span class="font-medium">{{ view.applied.title }}:</span>
      <span class="font-mono">{{ view.applied.from }} → {{ view.applied.to }}</span>
      <span class="flex-1" />
      <button class="px-2 py-0.5 rounded border kt-text-caption border-warm-300 dark:border-warm-700 text-warm-500 hover:text-warm-700 flex items-center gap-1" data-test="view-proposal-undo" @click="undoApplied(view)">
        <div class="i-carbon-undo" />
        <span>{{ t("viewProposal.undo") }}</span>
      </button>
      <button class="i-carbon-close text-warm-400 hover:text-coral" :title="t('viewProposal.dismiss')" :aria-label="t('viewProposal.dismiss')" data-test="view-proposal-dismiss" @click="dismissApplied(view)" />
    </div>
    <div v-if="view.notice" class="flex items-center gap-2 text-warm-500" data-test="view-proposal-notice">
      <div class="i-carbon-warning-alt text-amber" />
      <span>{{ t("viewProposal.rolledBack") }}</span>
      <span class="flex-1" />
      <button class="i-carbon-close text-warm-400 hover:text-coral" :title="t('viewProposal.dismiss')" :aria-label="t('viewProposal.dismiss')" data-test="view-proposal-notice-dismiss" @click="dismissApplied(view)" />
    </div>
  </div>
</template>

<script setup>
import { computed } from "vue"

import { ASKS_SIGN } from "@/design/signs"
import { applyProposal, cancelProposal, dismissApplied, undoApplied, undoAvailable } from "./viewController.js"
import { useI18n } from "@/platform/i18n/i18n"

const props = defineProps({ view: { type: Object, required: true } })

const { t } = useI18n()

const proposal = computed(() => props.view.proposal)
const undoable = computed(() => undoAvailable(props.view))
</script>
