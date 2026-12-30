<template>
  <div v-if="talk.on.value" class="kt-v2-b flex flex-wrap items-center gap-x-2.5 gap-y-1 min-w-0 px-2.5 py-1.5 rounded-lg border kt-text-caption" :class="failed ? 'bg-amber/10 border-amber/30' : 'border-iolite/25 bg-iolite/5'" :data-state="doing" data-test="talk-line">
    <span class="shrink-0" :class="sign" aria-hidden="true" />
    <VoiceLevels v-if="hears" :levels="talk.levels.value.slice(-10)" />
    <span class="flex-1 basis-28 min-w-0 text-warm-700 dark:text-warm-200 break-words" role="status">{{ said }}</span>
    <span v-if="goesTo" class="min-w-0 max-w-32 truncate text-warm-500" :title="t('voice.goesTo', { model: goesTo })" data-test="talk-goes-to">{{ goesTo }}</span>
    <span class="ml-auto shrink-0 flex items-center gap-1">
      <button v-if="reading" type="button" :class="LOUD" data-test="talk-hush" @mousedown.prevent @click="stopReading()">{{ t("talk.hush") }}</button>
      <button v-if="repair" type="button" :class="LOUD" data-test="talk-choose" @click="repair.go()">{{ t(repair.label) }}</button>
      <button v-if="failed" type="button" :class="LOUD" data-test="talk-retry" @click="talk.open()">{{ t("voice.retry") }}</button>
      <button v-else-if="talk.state.value === 'paused'" type="button" :class="LOUD" data-test="talk-go-on" @click="talk.open()">{{ t("talk.goOn") }}</button>
      <button v-else type="button" :class="QUIET" data-test="talk-pause" @mousedown.prevent @click="talk.pause()">{{ t("talk.pause") }}</button>
      <button type="button" :class="QUIET" data-test="talk-end" @mousedown.prevent @click="talk.end()">{{ t("talk.endShort") }}</button>
    </span>
  </div>
</template>

<script setup>
import { computed } from "vue"

import { useI18n } from "@/platform/i18n/i18n"
import { repairOf } from "@/features/voice/hearing/failure"
import { hearingModel } from "@/features/voice/hearing/model"
import VoiceLevels from "@/features/voice/hearing/VoiceLevels.vue"
import { reading, stopReading } from "@/features/voice/reading/reader"

/** Over the message box while somebody talks: whose turn it is, and how to be silent, pause and end. */
const props = defineProps({
  talk: { type: Object, required: true }, // of `useConversation`
  name: { type: String, default: "" }, // of the creature
  works: { type: Boolean, default: false },
})

const BUTTON = "shrink-0 min-h-6 [@media(pointer:coarse)]:min-h-11 px-1.5 [@media(pointer:coarse)]:px-3 border-0 bg-transparent rounded-md kt-text-caption"
const QUIET = `${BUTTON} text-warm-500 hover:text-warm-700 dark:hover:text-warm-200`
const LOUD = `${BUTTON} font-medium text-iolite dark:text-iolite-light hover:bg-iolite/10`

const { t } = useI18n()
const failed = computed(() => props.talk.state.value === "failed")
const hears = computed(() => props.talk.state.value === "open")
/** Where what is said is written down: the source bound at the microphone, or the model of KT. */
const goesTo = computed(() => {
  const source = props.talk.bound?.value
  if (!source) return ""
  return source.kind === "client" ? source.label : hearingModel.value || t("voiceModel.browserServer")
})
const repair = computed(() => failed.value && repairOf(props.talk.problem.value?.code))
/** What goes on now, the nearest to the user first. */
const doing = computed(() => {
  const state = props.talk.state.value
  if (state !== "open") return state === "opening" && props.talk.writing.value ? "writing" : state
  if (props.talk.speaks.value) return "hearing"
  if (reading.value) return "reading"
  if (props.talk.writing.value) return "writing"
  return props.works ? "working" : "listening"
})
const SIGNS = {
  reading: "i-carbon-volume-up text-iolite dark:text-iolite-light",
  writing: "i-carbon-circle-dash animate-spin text-iolite dark:text-iolite-light",
  opening: "i-carbon-microphone text-warm-500",
  paused: "i-carbon-pause text-warm-500",
  failed: "i-carbon-warning text-amber-shadow dark:text-amber-light",
}
const sign = computed(() => SIGNS[doing.value] || "i-carbon-microphone text-coral-shadow dark:text-coral-light")
const said = computed(() => {
  const name = props.name
  if (failed.value) {
    const { code, kept, ...about } = props.talk.problem.value || {}
    return [t(`voice.failed.${code}`, about), kept && t("voice.kept")].filter(Boolean).join(" ")
  }
  if (doing.value === "paused") return t(`talk.paused.${props.talk.reason.value}`)
  if (doing.value === "opening") return t("voice.opening")
  if (doing.value === "writing") return t("voice.writing")
  return t(`talk.${doing.value}`, { name })
})
</script>
