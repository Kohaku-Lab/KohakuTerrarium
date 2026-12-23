<template>
  <span v-if="!state?.supported" class="text-warm-500" :title="state ? t('cluster.login.linux') : undefined">—</span>
  <span v-else class="inline-flex items-center gap-2">
    <el-switch size="small" :model-value="state.on" :disabled="away" :loading="busy" :title="away ? t('cluster.login.away') : undefined" :aria-label="t('cluster.login.header')" :data-test="`login-${nodeId}`" @change="change" />
    <span v-if="state.gone && !bare" class="kt-text-caption text-amber-shadow dark:text-amber-light" :title="state.gone">{{ t("cluster.login.gone") }}</span>
  </span>
</template>

<script setup>
import { ref } from "vue"
import { ElMessage } from "element-plus"

import { labAPI } from "@/platform/api/api"
import { useI18n } from "@/platform/i18n/i18n"

const props = defineProps({
  nodeId: { type: String, required: true },
  /** `{supported, on, gone}`, or nothing for a machine that never said. */
  state: { type: Object, default: undefined },
  away: { type: Boolean, default: false },
  /** Only the switch: the row around it says what is wrong. */
  bare: { type: Boolean, default: false },
})
const emit = defineEmits(["changed"])
const { t } = useI18n()
const busy = ref(false)

async function change(on) {
  busy.value = true
  try {
    emit("changed", await labAPI.setStartAtLogin(props.nodeId, on))
  } catch (e) {
    ElMessage.error(e?.response?.data?.detail || e.message)
  } finally {
    busy.value = false
  }
}
</script>
