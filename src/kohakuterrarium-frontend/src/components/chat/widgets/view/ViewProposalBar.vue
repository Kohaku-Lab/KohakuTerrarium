<template>
  <!-- The creature's pending proposal for one view, or the change just applied with its Undo. -->
  <div v-if="proposal || undoable" class="card px-3 py-2 flex flex-wrap items-center gap-2 text-[12px]" role="status" data-test="view-proposal">
    <div class="i-carbon-magic-wand text-iolite" />
    <template v-if="proposal">
      <span class="font-medium">{{ proposal.title }}:</span>
      <span class="font-mono">{{ proposal.from }} → {{ proposal.to }}</span>
      <span class="flex-1" />
      <button class="px-2 py-0.5 rounded border text-[11px] border-iolite bg-iolite/10 text-iolite hover:bg-iolite/20" data-test="view-proposal-apply" @click="applyProposal(view)">{{ t("viewProposal.apply") }}</button>
      <button class="px-2 py-0.5 rounded border text-[11px] border-warm-300 dark:border-warm-700 text-warm-500 hover:text-warm-700" data-test="view-proposal-cancel" @click="cancelProposal(view)">{{ t("common.cancel") }}</button>
    </template>
    <template v-else>
      <span class="text-warm-500">{{ t("viewProposal.applied") }}</span>
      <span class="font-medium">{{ view.applied.title }}:</span>
      <span class="font-mono">{{ view.applied.from }} → {{ view.applied.to }}</span>
      <span class="flex-1" />
      <button class="px-2 py-0.5 rounded border text-[11px] border-warm-300 dark:border-warm-700 text-warm-500 hover:text-warm-700 flex items-center gap-1" data-test="view-proposal-undo" @click="undoApplied(view)">
        <div class="i-carbon-undo" />
        <span>{{ t("viewProposal.undo") }}</span>
      </button>
      <button class="i-carbon-close text-warm-400 hover:text-coral" :title="t('viewProposal.dismiss')" :aria-label="t('viewProposal.dismiss')" data-test="view-proposal-dismiss" @click="dismissApplied(view)" />
    </template>
  </div>
</template>

<script setup>
import { computed } from "vue"

import { applyProposal, cancelProposal, dismissApplied, undoApplied, undoAvailable } from "./viewController.js"
import { useI18n } from "@/utils/i18n"

const props = defineProps({ view: { type: Object, required: true } })

const { t } = useI18n()

const proposal = computed(() => props.view.proposal)
const undoable = computed(() => undoAvailable(props.view))
</script>
