<template>
  <form class="px-4 py-3 flex flex-col gap-3" data-test="v2-check-form" @submit.prevent="save">
    <div class="flex items-center gap-2 flex-wrap"><WakingTime :trigger="trigger" @update="trigger = $event" /></div>
    <textarea ref="textEl" v-model="prompt" rows="3" class="kt-v2-edge w-full rounded-lg border bg-[var(--v2-card)] px-3 py-2 kt-text-body text-warm-800 dark:text-warm-100 outline-none focus:border-iolite resize-y" :placeholder="t('set.checks.example')" :aria-label="t('set.checks.text')" data-test="v2-check-text" />
    <p class="m-0 kt-text-caption text-warm-500">{{ t(joins ? "set.checks.noteDaily" : "set.checks.note") }}</p>
    <p v-if="error" class="m-0 kt-text-caption text-coral-shadow dark:text-coral-light" role="alert">{{ error }}</p>
    <div class="flex items-center justify-end gap-2">
      <button type="button" class="h-8 px-3 rounded-md kt-text-body text-warm-600 dark:text-warm-300 hover:bg-warm-200/60 dark:hover:bg-warm-800" @click="$emit('close')">{{ say("common.cancel") }}</button>
      <button type="submit" class="h-8 px-4 rounded-md kt-text-body bg-iolite text-white disabled:opacity-40" :disabled="!prompt.trim() || saving" data-test="v2-check-save">{{ saving ? t("set.saving") : say("common.save") }}</button>
    </div>
  </form>
</template>

<script setup>
import { computed, onMounted, ref } from "vue"

import { errorText } from "@/features/session/settings/settingsModel"
import { useV2T } from "@/platform/i18n/sessionTexts"
import { FIRST, SCHEDULE, timeOf, whenOf } from "@/features/triggers/schedule"
import { happeningOf } from "@/features/triggers/happenings"
import WakingTime from "@/features/triggers/WakingTime.vue"
import { terrariumAPI } from "@/platform/api/api"
import { useI18n } from "@/platform/i18n/i18n"

/** What the user has a creature told at a time or when something happens: a new check, or the one of the row `check`. */
const props = defineProps({
  session: { type: String, required: true },
  creature: { type: String, required: true },
  check: { type: Object, default: null },
})
const emit = defineEmits(["close", "saved"])

const t = useV2T()
const { t: say } = useI18n()
const textEl = ref(null)
const trigger = ref({ options: optionsOf(props.check?.time) })
const prompt = ref(props.check?.prompt || "")
const saving = ref(false)
const error = ref("")
/** Whether it hears it also while it works. */
const joins = computed(() => !!happeningOf(trigger.value) || timeOf(trigger.value).key === "daily_at")

/** The time of a schedule; a timer's as minutes, when it has whole ones. */
function optionsOf(time) {
  if (time && [...SCHEDULE, "what"].some((key) => time[key] != null)) return time
  const minutes = (time?.interval || 0) / 60
  const fits = Number.isInteger(minutes) && minutes >= 1 && minutes <= 1440
  return { every_minutes: fits ? minutes : FIRST.every_minutes }
}

async function save() {
  if (!prompt.value.trim() || saving.value) return
  const body = { prompt: prompt.value, ...whenOf(trigger.value) }
  saving.value = true
  error.value = ""
  try {
    await terrariumAPI.setCheck(props.session, props.creature, body, props.check?.trigger_id)
    emit("saved")
  } catch (err) {
    error.value = errorText(err)
  } finally {
    saving.value = false
  }
}

onMounted(() => textEl.value?.focus())
</script>
