<template>
  <ModalShell @close="$emit('close')">
    <template #title>{{ t("stopDialog.title") }}</template>
    <p class="kt-text-body text-warm-700 dark:text-warm-300">
      {{ question.before }}<span class="font-medium">{{ name }}</span
      >{{ question.after }}
    </p>
    <template #footer>
      <div class="flex justify-end gap-2">
        <button class="btn-secondary kt-text-body px-3 py-1.5" @click="$emit('close')">{{ t("common.cancel") }}</button>
        <button class="btn-primary kt-text-body px-3 py-1.5 !bg-[var(--kg-solid-coral)] hover:!bg-coral-shadow" :disabled="stopping" @click="onStop">
          {{ stopping ? t("stopDialog.stopping") : t("stopDialog.title") }}
        </button>
      </div>
    </template>
  </ModalShell>
</template>

<script setup>
import { computed, ref } from "vue"
import { ElMessage } from "element-plus"

import ModalShell from "@/design/ModalShell.vue"
import { stopRuntime } from "@/features/shell/store/runtimeLifecycle"
import { useSessionTitle } from "@/features/shell/store/useSessionTitle"
import { useTabsStore } from "@/features/shell/tabs/store/tabs"
import { apiErrorDetail } from "@/platform/api/apiErrors"
import { useI18n } from "@/platform/i18n/i18n"
import { around } from "@/platform/i18n/around"

const props = defineProps({ instance: { type: Object, required: true } })
const emit = defineEmits(["close", "stopped"])

const { t } = useI18n()
const { name } = useSessionTitle({ target: () => props.instance.id, given: () => [props.instance.config_name] })
const question = computed(() => around(t, "stopDialog.question"))
const tabs = useTabsStore()
const stopping = ref(false)

async function onStop() {
  stopping.value = true
  try {
    await stopRuntime(props.instance.id)
    // Close any open surface tabs for this target
    await tabs.detach(props.instance.id)
    emit("stopped")
  } catch (err) {
    ElMessage.error(t("stopDialog.failed", { name: name.value, error: apiErrorDetail(err) }))
  } finally {
    stopping.value = false
  }
}
</script>
