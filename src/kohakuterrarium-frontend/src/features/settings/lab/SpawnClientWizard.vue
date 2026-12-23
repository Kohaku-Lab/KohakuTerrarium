<template>
  <el-dialog v-model="visible" :title="t('cluster.wizard.title')" width="560px">
    <div class="space-y-3 text-[13px]">
      <p class="text-warm-500">{{ t("cluster.wizard.description") }}</p>

      <div>
        <label class="block kt-text-caption text-warm-400 mb-1">{{ t("cluster.wizard.hostUrl") }}</label>
        <el-input v-model="hostUrl" size="small" placeholder="ws://10.0.0.1:8100" />
        <p v-if="encryption" class="kt-text-caption text-warm-400 mt-1">{{ t(`cluster.wizard.${encryption}`) }}</p>
      </div>

      <div>
        <label class="block kt-text-caption text-warm-400 mb-1">{{ t("cluster.wizard.token") }}</label>
        <el-input v-model="token" size="small" type="password" show-password :placeholder="t('cluster.wizard.tokenPlaceholder')" />
        <p class="kt-text-caption text-warm-400 mt-1">{{ t("cluster.wizard.tokenHint") }}</p>
      </div>

      <div>
        <label class="block kt-text-caption text-warm-400 mb-1">{{ t("cluster.wizard.workerName") }}</label>
        <el-input v-model="workerName" size="small" placeholder="worker-1" />
      </div>

      <div>
        <el-checkbox v-model="atLogin" size="small" data-test="wizard-at-login">{{ t("cluster.login.choose") }}</el-checkbox>
        <p v-if="atLogin" class="kt-text-caption text-warm-400">{{ t("cluster.login.chosen") }}</p>
      </div>

      <div class="rounded border border-warm-200 dark:border-warm-700 bg-warm-50 dark:bg-warm-900 p-3" data-control="machine.command">
        <div class="flex items-center justify-between mb-2">
          <span class="kt-text-caption text-warm-400 uppercase tracking-wider">{{ t("cluster.wizard.command") }}</span>
          <el-button size="small" plain @click="copyCommand">
            <span class="i-carbon-copy mr-1" />
            {{ t("cluster.wizard.copy") }}
          </el-button>
        </div>
        <pre class="font-mono kt-text-caption whitespace-pre-wrap break-all text-warm-700 dark:text-warm-300">{{ commandText }}</pre>
      </div>

      <p class="kt-text-caption text-warm-400">{{ t("cluster.wizard.runHint") }}</p>
    </div>

    <template #footer>
      <el-button @click="visible = false">{{ t("common.close") }}</el-button>
    </template>
  </el-dialog>
</template>

<script setup>
import { computed, ref, watch } from "vue"
import { ElMessage } from "element-plus"

import { useClusterStore } from "@/features/cluster/store/cluster"
import { useHostsStore } from "@/platform/hosts/hosts"
import { pageOrigin } from "@/platform/hosts/pageOrigin"
import { copyText } from "@/platform/clipboard/clipboard"
import { nodesAPI } from "@/platform/api/api"
import { useI18n } from "@/platform/i18n/i18n"
import { joinEncryption, labJoinAddress } from "@/features/cluster/joinAddress"

const props = defineProps({ modelValue: { type: Boolean, default: false } })
const emit = defineEmits(["update:modelValue"])
const { t } = useI18n()
const cluster = useClusterStore()
const hosts = useHostsStore()

const visible = computed({
  get: () => props.modelValue,
  set: (v) => emit("update:modelValue", v),
})

const hostUrl = ref("")
const token = ref("")
const workerName = ref("worker-1")
const atLogin = ref(false)
const encryption = computed(() => joinEncryption(hostUrl.value))

async function fillAddress() {
  const page = hosts.activeHost?.url || pageOrigin()
  const { lab_bind: labBind } = await nodesAPI.labStatus().catch(() => ({}))
  if (!hostUrl.value) hostUrl.value = labJoinAddress(page, labBind)
}

watch(visible, (v) => {
  if (!v) return
  if (!hostUrl.value) fillAddress()
  if (!token.value && cluster.latestToken) {
    token.value = cluster.latestToken
  }
})

const commandText = computed(() => {
  const t1 = token.value || "<paste-token-here>"
  const u = hostUrl.value || "ws://<host>:8100"
  const n = workerName.value || "worker-1"
  if (atLogin.value) return `kt service install --client --name ${n} --host-url ${u} --host-token ${t1}`
  return `kt client --host ${u} --token ${t1} --name ${n}`
})

async function copyCommand() {
  try {
    await copyText(commandText.value)
    ElMessage.success(t("cluster.wizard.copied"))
  } catch {
    ElMessage.warning(t("cluster.wizard.copyFailed"))
  }
}
</script>
