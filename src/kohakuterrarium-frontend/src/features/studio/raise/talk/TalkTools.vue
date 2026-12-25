<template>
  <template v-if="here">
    <span v-if="note" class="min-w-0 truncate kt-text-caption text-warm-500" :class="{ 'tight:hidden': here.current && !creature.dirty }" :title="note" data-test="raise-note">{{ note }}</span>
    <TrialFolder v-if="kind === 'trial'" :folder="here.works_in" :apart="here.apart" :disabled="resting" @pick="raised.workIn" />
    <button v-if="kind === 'trial' && raised.state.value.earlier" type="button" class="h-7 px-2 shrink-0 rounded-md kt-text-caption text-warm-600 dark:text-warm-300 hover:bg-iolite/10 flex items-center gap-1 disabled:opacity-40" :title="t('raise.compare.hint')" :aria-label="t('raise.compare.both')" :disabled="resting || raised.state.value.keeper.busy" data-test="raise-compare-both" @click="both">
      <span :class="loading ? 'i-carbon-circle-dash animate-spin' : 'i-carbon-compare'" /><span class="tight:hidden">{{ t("raise.compare.both") }}</span>
    </button>
    <button v-if="here.exists" type="button" class="h-7 px-2 shrink-0 rounded-md kt-text-caption text-warm-600 dark:text-warm-300 hover:bg-iolite/10 flex items-center gap-1 disabled:opacity-40" :title="t('raise.talk.overHint')" :disabled="resting" data-test="raise-over" @click="raised.startOver(kind)"><span class="i-carbon-restart" />{{ t("raise.talk.over") }}</button>
  </template>
</template>

<script setup>
import { computed, ref } from "vue"

import { useStudioCreatureStore } from "@/features/studio/store/creature"
import { useI18n } from "@/platform/i18n/i18n"

import TrialFolder from "./TrialFolder.vue"

/** What belongs to a conversation of a creature: whether it is up to date, its folder, starting over. With little room, only what is not as usual. */
const props = defineProps({
  /** "trial" or "keeper". */
  kind: { type: String, required: true },
  /** Of `useRaised`. */
  raised: { type: Object, required: true },
})

const { t } = useI18n()
const creature = useStudioCreatureStore()
const here = computed(() => props.raised.state.value?.[props.kind])
const resting = computed(() => props.raised.busy.value || here.value.busy)

const loading = ref(false)
async function both() {
  loading.value = true
  await props.raised.compare()
  loading.value = false
}

/** Whether the trial has what the page shows. */
const note = computed(() => {
  if (props.kind !== "trial" || !here.value.session_id || here.value.fault) return ""
  if (creature.dirty) return t("raise.talk.unsaved")
  return here.value.current ? t("raise.talk.current") : t("raise.talk.later")
})
</script>
