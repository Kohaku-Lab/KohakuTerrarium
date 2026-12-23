<template>
  <div v-if="settings?.can_separate" class="flex flex-col gap-3" data-test="node-settings">
    <div>
      <div class="text-sm font-medium text-warm-800 dark:text-warm-100">{{ t("settings.node.title") }}</div>
      <div class="text-xs text-warm-500 mt-1">{{ t("settings.node.hint") }}</div>
    </div>
    <div v-if="settings.from_environment" class="text-xs px-3 py-2 rounded bg-amber/10 text-amber-shadow dark:text-amber-light" data-test="node-environment">{{ t("settings.node.env", { value: settings.from_environment }) }}</div>
    <el-radio-group :model-value="settings.process" data-test="node-process" @update:model-value="save">
      <el-radio value="same">{{ t("settings.node.same") }}</el-radio>
      <el-radio value="separate">{{ t("settings.node.separate") }}</el-radio>
    </el-radio-group>
    <div v-if="waits" class="text-xs text-warm-500" role="status" data-test="node-next">{{ t("settings.node.next") }}</div>
    <div v-if="node.isSeparate" class="flex flex-wrap items-center gap-x-3 gap-y-1">
      <el-button size="small" :disabled="node.asking" data-test="node-restart" @click="restart">{{ t("settings.node.restart") }}</el-button>
      <span class="text-xs text-warm-500">{{ t("settings.node.restartHint") }}</span>
    </div>
    <div v-if="leftOut" class="text-xs text-amber-shadow dark:text-amber-light" data-test="node-left-out">{{ t("node.leftOut", { names: leftOut }) }}</div>
  </div>
</template>

<script setup>
import { computed, onMounted, ref } from "vue"
import { ElMessage } from "element-plus"

import { useNodeProcessStore } from "@/features/cluster/store/nodeProcess"
import { settingsAPI } from "@/platform/api/api"
import { apiErrorDetail } from "@/platform/api/apiErrors"
import { useI18n } from "@/platform/i18n/i18n"

/** Whether creatures run in the server or in a process of their own, from its next start on. */
const { t } = useI18n()
const node = useNodeProcessStore()
const settings = ref(null)
const waits = computed(() => !settings.value.from_environment && (settings.value.process === "separate") !== node.isSeparate)
const leftOut = computed(() => (node.status.left_out || []).join(", "))

async function save(process) {
  try {
    settings.value = await settingsAPI.saveNode({ process })
  } catch (err) {
    ElMessage.error(apiErrorDetail(err))
  }
}

async function restart() {
  try {
    await node.restart()
    ElMessage.success(t("settings.node.restarted"))
  } catch (err) {
    ElMessage.error(apiErrorDetail(err))
  }
}

onMounted(async () => {
  try {
    settings.value = await settingsAPI.getNode()
  } catch {
    /* A server without the setting shows none. */
  }
})
</script>
