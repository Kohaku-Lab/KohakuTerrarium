<template>
  <el-dialog :model-value="true" :title="t('remote.ask.title', { name: request.name })" width="26rem" :close-on-click-modal="false" :before-close="later" align-center append-to-body>
    <div class="flex flex-col gap-3" data-test="agent-request">
      <p class="kt-text-body text-warm-600 dark:text-warm-300">{{ t("remote.agents.ask.compare") }}</p>
      <p class="text-center font-mono text-4xl tracking-[0.3em] pl-[0.3em] py-2 font-semibold text-[var(--kg-ink-amber)]" data-number>{{ request.number }}</p>
      <p class="kt-text-caption text-warm-500">{{ here ? t("remote.agents.ask.here") : t("remote.agents.ask.host", { host: request.host }) }}</p>
      <p class="kt-text-caption text-warm-500">{{ t("remote.agents.ask.means") }}</p>
      <p v-if="remote.error" class="kt-text-caption text-[var(--kg-ink-coral)]" role="alert">{{ remote.error }}</p>
    </div>
    <template #footer>
      <div class="flex justify-end gap-2">
        <KButton :disabled="remote.busy" data-action="refuse" @click="remote.answerAgent(request.id, false)">{{ t("remote.ask.refuse") }}</KButton>
        <KButton variant="primary" :disabled="remote.busy" data-action="allow" @click="remote.answerAgent(request.id, true)">{{ t("remote.ask.allow") }}</KButton>
      </div>
    </template>
  </el-dialog>
</template>

<script setup>
import { computed } from "vue"
import { ElMessage } from "element-plus"

import KButton from "@/design/ActionButton.vue"
import { useRemoteAccessStore } from "@/features/settings/remote/remoteAccess"
import { useI18n } from "@/platform/i18n/i18n"
import "@/platform/i18n/settingsTexts"

/** Asks at the computer whether an agent may use it. Closing it leaves the answer for later. */
const props = defineProps({ request: { type: Object, required: true } })

const { t } = useI18n()
const remote = useRemoteAccessStore()

/** A program on the computer with the browser, which has no site to name. */
const here = computed(() => ["localhost", "127.0.0.1", "[::1]"].includes(props.request.host))

function later() {
  remote.postpone(props.request.id)
  remote.answering = null
  ElMessage.info(t("remote.ask.later"))
}
</script>
