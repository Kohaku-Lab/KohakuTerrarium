<template>
  <div class="min-w-0 flex flex-wrap items-start gap-x-2 gap-y-1" data-test="return-failed">
    <div class="min-w-0 flex-1 basis-48">
      <slot />
      <p class="m-0 break-words kt-text-caption" :class="touch ? 'text-warm-700 dark:text-warm-200' : 'text-warm-600 dark:text-warm-300'" data-test="return-error">{{ inPageLanguage(failed, "error") }}</p>
      <p v-if="failed.againAt" class="m-0 kt-text-caption" :class="touch ? 'text-warm-600 dark:text-warm-400' : 'text-warm-500'" data-test="return-again">{{ t("machine.triesAgain", { time: momentLabel(failed.againAt, locale) }) }}</p>
    </div>
    <div class="shrink-0 flex items-center gap-1">
      <button type="button" class="rounded-md bg-iolite/10 text-iolite dark:text-iolite-light hover:bg-iolite hover:text-white disabled:opacity-50" :class="size" :disabled="busy" data-test="lab-restore-retry" @click="retry">{{ t("lab.restore.retry") }}</button>
      <button type="button" class="rounded-md text-warm-500 hover:text-warm-800 dark:hover:text-warm-100" :class="size" :disabled="busy" data-test="lab-restore-dismiss" @click="dismiss">{{ t("lab.restore.dismiss") }}</button>
    </div>
  </div>
</template>

<script setup>
import { computed, ref } from "vue"
import { ElMessage } from "element-plus"

import { momentLabel } from "@/features/cluster/away/useMachineTexts"
import { sessionAPI } from "@/platform/api/api"
import { apiErrorDetail } from "@/platform/api/apiErrors"
import { inPageLanguage } from "@/platform/api/said"
import { useI18n } from "@/platform/i18n/i18n"

/**
 * Why a session did not come back, `{error, said, againAt, path}`, with Retry (bring
 * it back now) and Dismiss (leave it). `done` follows either. The slot says
 * which session it is where the place does not.
 */
const props = defineProps({
  failed: { type: Object, required: true },
  touch: { type: Boolean, default: false },
})
const emit = defineEmits(["done"])

const { t, locale } = useI18n()
const busy = ref(false)
const size = computed(() => (props.touch ? "min-h-11 px-3.5 kt-text-body" : "h-6 px-2 kt-text-body"))

async function run(work) {
  busy.value = true
  try {
    await work()
  } catch (err) {
    ElMessage.error(apiErrorDetail(err))
  } finally {
    busy.value = false
    emit("done")
  }
}

const retry = () =>
  run(async () => {
    const outcome = await sessionAPI.retryRestore(props.failed.path)
    if (outcome?.status === "restored") ElMessage.success(t("lab.restore.retried"))
    else if (outcome?.error) ElMessage.error(inPageLanguage(outcome, "error"))
  })

const dismiss = () => run(() => sessionAPI.dismissRestore(props.failed.path))
</script>
