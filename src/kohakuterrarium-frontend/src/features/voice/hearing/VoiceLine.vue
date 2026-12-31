<template>
  <div v-if="shown" class="kt-voice-line kt-v2-b flex flex-wrap items-center gap-x-2.5 gap-y-1 min-w-0 px-2.5 py-1.5 rounded-lg border kt-text-caption" :class="wrong ? 'bg-amber/10 border-amber/30' : 'border-iolite/25 bg-iolite/5'" :data-state="state" data-test="voice-line">
    <template v-if="state === 'opening' || state === 'recording'">
      <span class="kt-voice-dot shrink-0" :class="{ 'is-live': state === 'recording' }" aria-hidden="true" />
      <span class="text-warm-700 dark:text-warm-200">{{ t(state === "opening" ? "voice.opening" : "voice.recording") }}</span>
      <template v-if="state === 'recording'">
        <VoiceLevels :levels="voice.levels.value" />
        <span class="tabular-nums text-warm-500" data-test="voice-time">{{ time }}</span>
        <span v-if="goesTo" class="flex-1 basis-20 min-w-0 truncate text-warm-500" :title="t('voice.goesTo', { model: goesTo })" data-test="voice-goes-to">{{ goesTo }}</span>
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
      <span v-if="retries && retryTo" class="shrink-0 text-warm-500" data-test="voice-retry-to">{{ t("voice.retryTo", { model: retryTo }) }}</span>
      <button v-if="repair" type="button" :class="LOUD" data-test="voice-choose" @click="repair.go()">{{ t(repair.label) }}</button>
      <button v-if="retries" type="button" :class="LOUD" data-test="voice-retry" @click="voice.retry()">{{ t(state === "dropped" ? "voice.getBack" : "voice.retry") }}</button>
      <button v-for="option in options" :key="option.kind" type="button" :class="blocked ? LOUD : QUIET" :data-test="option.kind === 'server' ? 'voice-retry-kt' : 'voice-retry-client'" @click="voice.retryWith(option.source)">{{ option.kind === "server" ? t("voice.tryKt") : t("voice.tryClient", { model: option.label }) }}</button>
      <button type="button" :class="[QUIET, 'inline-flex items-center']" :title="t(again ? 'voice.forget' : 'voice.close')" :aria-label="t(again ? 'voice.forget' : 'voice.close')" data-test="voice-dismiss" @click="voice.dismiss()"><span :class="again ? 'i-carbon-trash-can' : 'i-carbon-close'" /></button>
    </template>
    <div v-if="(state === 'recording' || state === 'writing') && voice.canPreview" class="kt-voice-preview basis-full min-w-0 h-[2lh] overflow-hidden flex flex-col justify-end kt-text-body text-warm-700 dark:text-warm-200" :data-test="voice.preview.value ? 'voice-preview' : null">
      <span dir="auto" class="shrink-0 whitespace-pre-wrap break-words">{{ voice.preview.value }}</span>
    </div>
  </div>
</template>

<script setup>
import { computed, watch } from "vue"

import { say } from "@/platform/device/say"
import { useI18n } from "@/platform/i18n/i18n"
import VoiceLevels from "@/features/voice/hearing/VoiceLevels.vue"
import { repairOf } from "@/features/voice/hearing/failure"
import { hearingModel } from "@/features/voice/hearing/model"

/** Over a message box: what goes on with a recording, how to end it, and what one can do when nothing came of it. */
const props = defineProps({
  voice: { type: Object, required: true }, // of `useVoiceInput`
})

const BUTTON = "shrink-0 min-h-6 [@media(pointer:coarse)]:min-h-11 px-1.5 [@media(pointer:coarse)]:px-3 border-0 bg-transparent rounded-md kt-text-caption"
const QUIET = `${BUTTON} text-warm-500 hover:text-warm-700 dark:hover:text-warm-200`
const LOUD = `${BUTTON} font-medium text-iolite dark:text-iolite-light hover:bg-iolite/10`

const { t } = useI18n()
const state = computed(() => props.voice.state.value)
const problem = computed(() => props.voice.problem.value)
/** The source the recording began with, also when this browser was chosen meanwhile. */
const goesTo = computed(() => {
  const model = props.voice.bound.value
  return model?.kind === "client" ? model.label : hearingModel.value
})
const shown = computed(() => state.value !== "idle")
const wrong = computed(() => state.value === "failed" && problem.value?.code !== "waits")
const again = computed(() => state.value === "dropped" || props.voice.hasRecording.value)
const blocked = computed(() => again.value && props.voice.retryBlocked.value)
const retries = computed(() => again.value && !blocked.value)
const options = computed(() => (again.value ? props.voice.retryOptions.value : []))
const retryTo = computed(() => {
  const source = props.voice.retrySource.value
  if (!source) return ""
  return source.kind === "client" ? source.label : hearingModel.value || t("voice.ktModel")
})
const repair = computed(() => state.value === "failed" && repairOf(problem.value?.code))
const said = computed(() => {
  if (state.value === "dropped") return t("voice.dropped")
  const { code, kept, ...about } = problem.value || {}
  const why = t(`voice.failed.${code}`, about)
  return kept ? `${why} ${t("voice.kept")}` : why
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
</style>
