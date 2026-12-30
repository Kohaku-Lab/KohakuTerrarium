<template>
  <div v-if="here" class="kt-v2-line shrink-0 min-h-10 px-2 py-1 flex flex-wrap items-center gap-y-0.5 border-b" :data-test="`raise-tools-${kind}`">
    <span v-if="kind === 'keeper'" class="flex-1 min-w-0 px-1 truncate kt-text-caption text-warm-500" data-test="raise-seen"
      ><span class="i-carbon-view align-[-2px] mr-1.5" aria-hidden="true" />{{ t("design.sees") }} <b class="font-semibold text-warm-700 dark:text-warm-200">{{ seen }}</b></span
    >
    <template v-else>
      <TrialFolder :folder="here.works_in" :apart="here.apart" :disabled="resting" @pick="raised.workIn" />
      <button v-for="one in here.wakes" :key="`${one.creature || ''}/${one.id}`" type="button" :class="TOOL" :title="t('raise.wakes.rests')" :disabled="resting" :data-test="`raise-wake-${one.id}`" @click="raised.wake(one.id, one.creature)">
        <span class="i-carbon-alarm shrink-0" aria-hidden="true" />{{ one.when ? t("raise.wakes.nowAs", { when: timeText(one.when, t) }) : t("raise.wakes.now", { time: clockTime(one.at) }) }}<template v-if="one.creature"> · {{ one.creature }}</template>
      </button>
      <span class="flex-1" />
      <span v-if="here.session_id && !here.current && !here.fault" class="min-w-0 truncate kt-text-caption text-warm-500" data-test="raise-note">{{ t("raise.talk.later") }}</span>
      <button v-if="here.session_id && here.exists" type="button" :class="TOOL" :title="t('design.wrong.hint')" :disabled="resting" data-test="raise-wrong" @click="raised.tellKeeper(t('design.wrong.tell'))"><span class="i-carbon-edit shrink-0" aria-hidden="true" />{{ t("design.wrong.label") }}</button>
    </template>
    <button v-if="here.exists" type="button" :class="TOOL" :title="`${t('raise.talk.over')}: ${t('raise.talk.overHint')}`" :aria-label="t('raise.talk.over')" :disabled="resting" data-test="raise-over" @click="raised.startOver(kind)">
      <span class="i-carbon-restart shrink-0" aria-hidden="true" /><template v-if="!here.session_id">{{ t("raise.talk.over") }}</template>
    </button>
  </div>
</template>

<script setup>
import { computed } from "vue"

import { timeText } from "@/features/triggers/timeText"
import { useI18n } from "@/platform/i18n/i18n"
import { clockTime } from "@/platform/time/clockTime"

import TrialFolder from "./TrialFolder.vue"

/** Above a conversation in Studio: what the keeper sees, or the folder of the trial and waking it now; and starting over. */
const props = defineProps({
  /** "trial" or "keeper". */
  kind: { type: String, required: true },
  /** Of `useRaised`. */
  raised: { type: Object, required: true },
  /** What the page has open. */
  seen: { type: String, default: "" },
})

const TOOL = "h-8 px-1.5 shrink-0 rounded-md kt-text-caption text-warm-600 dark:text-warm-300 hover:bg-iolite/10 flex items-center justify-center gap-1 disabled:opacity-40"

const { t } = useI18n()
const here = computed(() => props.raised.state.value?.[props.kind])
const resting = computed(() => props.raised.busy.value || here.value.busy)
</script>
