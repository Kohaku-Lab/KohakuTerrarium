<template>
  <section v-if="told !== drive.at" class="kt-tap kt-v2-b kt-v2-edge kt-v2-panel min-w-0 px-3 py-2.5 rounded-lg border flex flex-col gap-1" :data-test="`stopped-${drive.drive_id}`">
    <p v-if="$slots.default" class="m-0 flex gap-2 kt-text-caption text-warm-600 dark:text-warm-400"><slot /></p>
    <p v-if="drive.title" class="m-0 kt-text-body font-medium text-warm-800 dark:text-warm-100 break-words line-clamp-2">{{ drive.title }}</p>
    <p class="m-0 flex items-start gap-1.5 kt-text-caption text-warm-700 dark:text-warm-200 break-words" data-test="stopped-why">
      <span class="shrink-0 mt-0.5" :class="[look.icon, TONE_TEXT[look.tone]]" /><span class="min-w-0">{{ words.stoppedLine(drive) }}</span>
    </p>
    <p v-if="drive.last" class="m-0 kt-text-caption text-warm-500 break-words line-clamp-2" :title="drive.last" data-test="stopped-last">{{ drive.last }}</p>
    <form v-if="!readonly" class="mt-1 flex flex-wrap items-center gap-2 kt-text-caption" @submit.prevent="goOn">
      <label v-if="drive.limit" class="self-stretch flex items-center gap-1.5 text-warm-600 dark:text-warm-300"> <input v-model.number="more" type="number" min="1" required inputmode="numeric" class="kt-v2-edge w-16 h-full px-2 py-1 rounded-md border bg-transparent text-right font-mono text-warm-800 dark:text-warm-100" data-test="stopped-more" />{{ t(`more.${drive.reason}`, { n: more }) }} </label>
      <button type="submit" class="px-2.5 py-1 rounded-md bg-iolite text-white font-medium hover:bg-iolite-shadow disabled:opacity-60" :disabled="asking" data-test="stopped-go-on">{{ drive.money?.more ? words.allow(drive.money.more) : t(drive.limit ? "stop.giveMore" : "stop.goOn") }}</button>
      <button type="button" class="kt-v2-edge px-2.5 py-1 rounded-md border text-warm-700 dark:text-warm-200 hover:border-iolite/50 disabled:opacity-60" :disabled="asking" data-test="stopped-finish" @click="decide(() => drivesAPI.finish(sessionId, drive.drive_id))">{{ t("stop.done") }}</button>
    </form>
  </section>
</template>

<script setup>
import { ElMessage } from "element-plus"
import { computed, ref, watch } from "vue"

import { drivesAPI } from "@/features/drives/store/drivesApi"
import { TONE_TEXT, statusDisplay } from "@/features/drives/store/driveStatus"
import { useDriveText } from "@/features/drives/store/useDriveText"
import { apiErrorDetail } from "@/platform/api/apiErrors"

/**
 * A drive that stopped and needs the user: why, what its last turn said, and the two
 * answers. `drive` is what the server tells of the stop, with `drive_id` and, where no
 * page names it already, `title`. `deciding(true)` comes with a click, `deciding(false)`
 * after the answer of KT; the drive can leave its list between them.
 */
const props = defineProps({
  sessionId: { type: String, required: true },
  drive: { type: Object, required: true },
  readonly: { type: Boolean, default: false },
})
const emit = defineEmits(["deciding", "decided"])
// It stays under the pointer until the click is over.
const CLICK_MS = 300

const words = useDriveText()
const { t } = words
const asking = ref(false)
/** The stop the user decided about; the next list no longer has it. */
const told = ref("")
const unit = computed(() => (props.drive.reason === "time" ? 60 : 1))
const more = ref(1)
const look = computed(() => statusDisplay(props.drive.reason === "blocked" ? "blocked" : "stopped"))

watch(
  () => [props.drive.drive_id, props.drive.limit],
  () => (more.value = Math.max(1, Math.round((props.drive.limit || 0) / unit.value))),
  { immediate: true },
)

const goOn = () => decide(() => drivesAPI.goOn(props.sessionId, props.drive.drive_id, props.drive.limit ? more.value * unit.value : null))

async function decide(call) {
  asking.value = true
  emit("deciding", true)
  const clicked = new Promise((resolve) => setTimeout(resolve, CLICK_MS))
  try {
    await Promise.all([call(), clicked])
    told.value = props.drive.at
    emit("decided", props.drive.drive_id)
  } catch (err) {
    ElMessage.error(apiErrorDetail(err))
  } finally {
    asking.value = false
    emit("deciding", false)
  }
}
</script>
