<template>
  <el-dialog v-model="visible" :title="t('joining.command.title')" width="min(560px, 94vw)" append-to-body>
    <div class="space-y-3 kt-text-body">
      <div>
        <label class="block text-warm-500 mb-1" for="join-name">{{ t("joining.command.name") }}</label>
        <el-input id="join-name" v-model="name" size="small" spellcheck="false" :placeholder="atLogin ? 'worker-1' : t('joining.command.name.empty')" data-test="join-name" />
      </div>
      <div>
        <el-checkbox v-model="atLogin" size="small" data-test="join-at-login">{{ t("cluster.login.choose") }}</el-checkbox>
        <p v-if="atLogin" class="kt-text-caption text-warm-500">{{ t("cluster.login.chosen") }}</p>
      </div>
      <div class="rounded border border-warm-200 dark:border-warm-700 bg-warm-50 dark:bg-warm-900 p-3" data-control="machine.command">
        <div class="flex items-center justify-between mb-2">
          <span class="kt-text-micro text-warm-500 uppercase tracking-wider">{{ t("cluster.wizard.command") }}</span>
          <KButton size="sm" icon="i-carbon-copy" :disabled="!command" @click="copy">{{ t("cluster.wizard.copy") }}</KButton>
        </div>
        <pre class="m-0 font-mono kt-text-caption whitespace-pre-wrap break-all select-all text-warm-700 dark:text-warm-200">{{ command }}</pre>
      </div>
      <p v-if="encryption" class="kt-text-caption text-warm-500">{{ t(`cluster.wizard.${encryption}`) }}</p>
      <p class="kt-text-caption text-warm-500">{{ t("cluster.wizard.runHint") }}</p>
      <details class="kt-text-caption text-warm-500" data-test="join-install">
        <FoldSummary>{{ t("joining.command.install") }}</FoldSummary>
        <p v-for="line in INSTALL" :key="line.system" class="mt-2 mb-0">
          {{ line.system }}
          <code class="block mt-0.5 font-mono break-all select-all text-warm-700 dark:text-warm-200">{{ line.command }}</code>
        </p>
      </details>
    </div>
  </el-dialog>
</template>

<script setup>
import { computed, ref } from "vue"
import { ElMessage } from "element-plus"

import FoldSummary from "@/design/text/FoldSummary.vue"
import KButton from "@/design/ActionButton.vue"
import { joinEncryption } from "@/features/cluster/joinAddress"
import { useJoiningStore } from "@/features/settings/lab/joining/joining"
import { copyText } from "@/platform/clipboard/clipboard"
import { useI18n } from "@/platform/i18n/i18n"

const RELEASE = "https://github.com/Kohaku-Lab/KohakuTerrarium/releases/download/manifests-stable"
const INSTALL = [
  { system: "Linux, macOS", command: `curl -fsSL ${RELEASE}/install.sh | sh` },
  { system: "Windows (PowerShell)", command: `irm ${RELEASE}/install.ps1 | iex` },
]
/** The same line with a name for the machine, or one that also starts it at login. */
const visible = defineModel({ type: Boolean, default: false })

const { t } = useI18n()
const joining = useJoiningStore()
const name = ref("")
const atLogin = ref(false)
/** One word for a shell of any system. */
const oneWord = computed(() => name.value.trim().replace(/[^\p{L}\p{N}._-]+/gu, "-"))
const command = computed(() => joining.command({ name: oneWord.value, atLogin: atLogin.value }))
const encryption = computed(() => joinEncryption(joining.address))

async function copy() {
  try {
    await copyText(command.value)
    ElMessage.success(t("cluster.wizard.copied"))
  } catch {
    ElMessage.warning(t("cluster.wizard.copyFailed"))
  }
}
</script>
