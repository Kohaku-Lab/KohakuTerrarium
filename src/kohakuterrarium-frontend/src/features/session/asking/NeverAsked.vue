<template>
  <p v-if="line" class="m-0 kt-text-caption text-warm-600 dark:text-warm-400 flex flex-wrap items-center gap-x-2" role="status" data-test="never-asked">
    <span>{{ line }}</span>
    <template v-if="!isBack">
      <span aria-hidden="true">·</span>
      <button type="button" class="kt-tap-around text-iolite dark:text-iolite-light hover:underline disabled:opacity-60" :disabled="busy" data-test="never-asked-back" @click="goBack">{{ t("asking.asBefore") }}</button>
      <template v-if="mayOpen">
        <span aria-hidden="true">·</span>
        <button type="button" class="kt-tap-around text-iolite dark:text-iolite-light hover:underline" data-test="never-asked-settings" @click="open">{{ t("asking.openSettings") }}</button>
      </template>
      <span v-if="error" class="text-coral-shadow dark:text-coral-light break-words" role="alert">{{ t("asking.failed", { error }) }}</span>
    </template>
  </p>
</template>

<script setup>
import { computed, ref } from "vue"

import { useAsking, useAskingSettings } from "@/features/session/model/useAsking"
import { useSessionV2 } from "@/features/session/model/sessionContext"
import { useV2T } from "@/platform/i18n/sessionTexts"

/** Under the approval `question` that the user answered with "never ask again", in the chat of the creature `name`: whose creatures that was about and the way back, for as long as it holds. */
const props = defineProps({
  question: { type: String, required: true },
  name: { type: String, required: true },
})

const t = useV2T()
const { told, busy, error, askAsBefore } = useAsking(useSessionV2(), () => props.name)
const { mayOpen, open } = useAskingSettings()
const isBack = ref(false)
const line = computed(() => {
  if (isBack.value) return told.value?.asks ? t("asking.backAgain") : ""
  const ended = told.value?.ended
  if (ended?.question !== props.question) return ""
  return t(ended.reach === "mine" ? "asking.endedMine" : "asking.endedAll")
})

async function goBack() {
  isBack.value = await askAsBefore(props.question)
}
</script>
