<template>
  <div v-if="shown" class="kt-voice-line kt-v2-b flex flex-wrap items-center gap-x-2.5 gap-y-1 min-w-0 px-2.5 py-1.5 rounded-lg border kt-text-caption" :class="wrong ? 'bg-amber/10 border-amber/30' : 'border-iolite/25 bg-iolite/5'" :data-state="state" data-test="voice-line">
    <template v-if="state === 'opening' || state === 'recording'">
      <span class="kt-voice-dot shrink-0" :class="{ 'is-live': state === 'recording' }" aria-hidden="true" />
      <span class="text-warm-700 dark:text-warm-200">{{ t(state === "opening" ? "voice.opening" : "voice.recording") }}</span>
      <template v-if="state === 'recording'">
        <span class="kt-voice-levels" aria-hidden="true"><i v-for="(level, i) in voice.levels.value" :key="i" :style="{ height: `${15 + level * 85}%` }" /></span>
        <span class="tabular-nums text-warm-500" data-test="voice-time">{{ time }}</span>
        <span v-if="hearingModel" class="flex-1 basis-20 min-w-0 truncate text-warm-500" :title="t('voice.goesTo', { model: hearingModel })" data-test="voice-goes-to">{{ hearingModel }}</span>
      </template>
      <span class="ml-auto shrink-0 flex items-center gap-1">
        <button type="button" :class="QUIET" data-test="voice-discard" @mousedown.prevent @click="voice.cancel()">{{ t("voice.discard") }}</button>
        <button v-if="state === 'recording'" type="button" :class="LOUD" data-test="voice-done" @mousedown.prevent @click="voice.stop()">{{ t("voice.done") }}</button>
      </span>
    </template>
    <template v-else-if="state === 'writing'">
      <span class="i-carbon-circle-dash animate-spin shrink-0 text-iolite dark:text-iolite-light" aria-hidden="true" />
      <span class="flex-1 min-w-0 text-warm-700 dark:text-warm-200">{{ t("voice.writing") }}</span>
      <button type="button" :class="QUIET" @click="voice.cancel()">{{ t("voice.cancel") }}</button>
    </template>
    <template v-else-if="state === 'written'">
      <span class="i-carbon-microphone shrink-0 text-iolite dark:text-iolite-light" aria-hidden="true" />
      <span class="flex-1 min-w-0 text-warm-600 dark:text-warm-300 break-words" role="status">{{ voice.done.value?.byPhone ? t("voice.writtenByPhone") : t("voice.written", { model: voice.done.value?.model }) }}</span>
      <button type="button" :class="LOUD" data-test="voice-undo" @mousedown.prevent @click="voice.undo()">{{ t("voice.undo") }}</button>
    </template>
    <template v-else>
      <span class="shrink-0" :class="wrong ? 'i-carbon-warning text-amber-shadow dark:text-amber-light' : 'i-carbon-microphone-off text-warm-500'" aria-hidden="true" />
      <span class="flex-1 basis-48 min-w-0 text-warm-700 dark:text-warm-200 break-words" role="status" data-test="voice-problem">{{ said }}</span>
      <button v-if="chooses" type="button" :class="LOUD" data-test="voice-choose" @click="chooseModel">{{ t("voice.choose") }}</button>
      <button v-if="again" type="button" :class="LOUD" data-test="voice-retry" @click="voice.retry()">{{ t(state === "dropped" ? "voice.getBack" : "voice.retry") }}</button>
      <button type="button" :class="[QUIET, 'inline-flex items-center']" :title="t(again ? 'voice.forget' : 'voice.close')" :aria-label="t(again ? 'voice.forget' : 'voice.close')" data-test="voice-dismiss" @click="voice.dismiss()"><span :class="again ? 'i-carbon-trash-can' : 'i-carbon-close'" /></button>
    </template>
  </div>
</template>

<script setup>
import { computed, watch } from "vue"

import { say } from "@/platform/device/say"
import { useI18n } from "@/platform/i18n/i18n"
import { chooseModel, hearingModel } from "@/features/voice/hearing/model"

/** Over a message box: what goes on with a recording, how to end it, and what one can do when nothing came of it. */
const props = defineProps({
  voice: { type: Object, required: true }, // of `useVoiceInput`
})

const BUTTON = "shrink-0 min-h-6 [@media(pointer:coarse)]:min-h-11 px-1.5 [@media(pointer:coarse)]:px-3 border-0 bg-transparent rounded-md kt-text-caption"
const QUIET = `${BUTTON} text-warm-500 hover:text-warm-700 dark:hover:text-warm-200`
const LOUD = `${BUTTON} font-medium text-iolite dark:text-iolite-light hover:bg-iolite/10`
/** What another model or a key would repair. */
const OF_MODEL = new Set(["no_model", "no_key", "bad_key", "too_long"])

const { t } = useI18n()
const state = computed(() => props.voice.state.value)
const problem = computed(() => props.voice.problem.value)
const shown = computed(() => state.value !== "idle")
const wrong = computed(() => state.value === "failed" && problem.value?.code !== "waits")
const again = computed(() => state.value === "dropped" || props.voice.hasRecording.value)
const chooses = computed(() => state.value === "failed" && OF_MODEL.has(problem.value?.code))
const said = computed(() => {
  if (state.value === "dropped") return t("voice.dropped")
  const { code, detail, kept } = problem.value || {}
  const why = t(`voice.failed.${code}`, { detail })
  return kept && code !== "waits" ? `${why} ${t("voice.kept")}` : why
})
const time = computed(() => {
  const whole = Math.floor(props.voice.seconds.value)
  return `${Math.floor(whole / 60)}:${String(whole % 60).padStart(2, "0")}`
})

watch(state, (now) => ["recording", "writing"].includes(now) && say(t(`voice.${now}`)))
</script>

<style scoped>
.kt-voice-dot {
  width: 0.5rem;
  height: 0.5rem;
  border-radius: 50%;
  background: var(--kg-muted);
}
.kt-voice-dot.is-live {
  background: var(--kg-mark-coral);
}
.kt-voice-levels {
  display: inline-flex;
  align-items: center;
  gap: 2px;
  height: 1rem;
}
.kt-voice-levels i {
  width: 2px;
  border-radius: 1px;
  background: var(--kg-mark-iolite);
}
</style>
