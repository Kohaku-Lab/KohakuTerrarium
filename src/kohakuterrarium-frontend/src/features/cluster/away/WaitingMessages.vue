<template>
  <ul v-if="inputs.length" class="m-0 p-0 list-none w-full max-w-lg flex flex-col gap-1.5 text-left" data-test="machine-waiting">
    <li v-for="one in inputs" :key="one.event_id" class="flex items-center gap-2 px-3 py-1.5 rounded-lg bg-amber/5 border border-amber/20 kt-text-body" :class="{ 'opacity-50': leaving === one.event_id }">
      <span class="i-carbon-time text-amber/60 kt-text-body shrink-0" />
      <div class="min-w-0 flex-1 flex flex-wrap items-center gap-x-2">
        <span class="min-w-0 flex-1 basis-48 truncate text-warm-600 dark:text-warm-300">{{ extractTextPreview(one.content) }}</span>
        <span class="shrink-0 kt-text-caption text-warm-500" :title="t('machine.waitsForHint', { machine: one.machine })">{{ t("machine.waitsFor", { machine: one.machine, time: momentLabel(one.typed_at * 1000, locale) }) }}</span>
      </div>
      <button type="button" class="kt-tap-around shrink-0 i-carbon-close kt-text-body text-warm-400 hover:text-coral" :title="t('machine.takeBack')" :aria-label="t('machine.takeBack')" :disabled="!!leaving" @click="takeBack(one)" />
    </li>
  </ul>
</template>

<script setup>
import { ref, watch } from "vue"

import { sayNotTakenBack } from "@/features/cluster/away/notTakenBack"
import { momentLabel } from "@/features/cluster/away/useMachineTexts"
import { terrariumAPI } from "@/platform/api/api"
import { useI18n } from "@/platform/i18n/i18n"
import { extractTextPreview } from "@/features/chat/message/multimodal"

/** What the user typed for the creatures of a session that waits for its machine. */
const props = defineProps({ sessionId: { type: String, required: true } })

const { t, locale } = useI18n()
const inputs = ref([])
const leaving = ref("")

async function load() {
  const asked = props.sessionId
  try {
    const answer = await terrariumAPI.waitingInputs(asked)
    if (asked === props.sessionId) inputs.value = answer.inputs
  } catch (err) {
    console.debug("Waiting messages not read:", err)
  }
}

async function takeBack(one) {
  leaving.value = one.event_id
  try {
    await terrariumAPI.withdrawInput(props.sessionId, one.creature_id, one.event_id)
  } catch (err) {
    console.warn("Message not taken back:", err)
    sayNotTakenBack(t)
  } finally {
    leaving.value = ""
  }
  await load()
}

watch(() => props.sessionId, load, { immediate: true })
</script>
