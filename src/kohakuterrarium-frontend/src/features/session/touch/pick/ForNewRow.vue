<template>
  <div class="kt-v2-line border-b">
    <button type="button" class="w-full min-h-11 px-4 flex items-center gap-3 text-left text-sm text-warm-700 dark:text-warm-200 active:bg-warm-200/60 dark:active:bg-warm-800 disabled:opacity-60" role="checkbox" :aria-checked="ticked" :aria-describedby="stays || error ? noteId : undefined" :disabled="disabled || busy || !forNew.settled.value" data-test="model-for-new" @click="press">
      <span class="flex-1 min-w-0">{{ t("switcher.alsoForNew") }}</span>
      <span v-if="busy" class="i-carbon-circle-dash animate-spin text-aquamarine text-lg shrink-0" />
      <span v-else class="text-lg shrink-0" :class="ticked ? 'i-carbon-checkbox-checked text-iolite dark:text-iolite-light' : 'i-carbon-checkbox text-warm-400'" />
    </button>
    <p v-if="error" :id="noteId" class="m-0 px-4 pb-2.5 text-sm text-coral-shadow dark:text-coral-light break-words" role="alert" data-test="model-for-new-error">{{ error }}</p>
    <p v-else-if="stays" :id="noteId" class="m-0 px-4 pb-2.5 kt-text-caption text-warm-600 dark:text-warm-400 break-words" role="status" data-test="model-for-new-stays">{{ t("switcher.forNewAlready", { model: modelLine(forNew.selector.value, models, t) }) }}</p>
  </div>
</template>

<script setup>
import { computed, ref, useId, watch } from "vue"

import { modelLine, sameChoice } from "@/features/models/named/optionWords"
import { apiErrorDetail } from "@/platform/api/apiErrors"
import { useI18n } from "@/platform/i18n/i18n"

/**
 * Whether new creatures start with exactly the model `current`, its options included. A press
 * saves it for them, another one brings back what they had before; where that is not known it
 * says what they start with. `forNew` is of `useForNewCreatures`.
 */
const props = defineProps({
  current: { type: String, required: true },
  models: { type: Array, required: true },
  forNew: { type: Object, required: true },
  disabled: { type: Boolean, default: false },
})
const emit = defineEmits(["saved"])

const { t } = useI18n()
const noteId = useId()
const busy = ref(false)
const error = ref("")
const stays = ref(false)

const ticked = computed(() => sameChoice(props.forNew.selector.value, props.current, props.models))
watch([() => props.current, props.forNew.selector], () => {
  stays.value = false
  error.value = ""
})

async function press() {
  const { before, save, giveBack } = props.forNew
  if (ticked.value && before.value === null) return void (stays.value = true)
  busy.value = true
  error.value = ""
  try {
    await (ticked.value ? giveBack() : save(props.current))
    emit("saved")
  } catch (err) {
    error.value = t("switcher.newNotSaved", { error: apiErrorDetail(err) })
  } finally {
    busy.value = false
  }
}
</script>
