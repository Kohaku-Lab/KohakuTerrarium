<template>
  <el-dialog :model-value="true" :title="t('remote.ask.title', { name })" width="26rem" :close-on-click-modal="false" :before-close="later" align-center append-to-body>
    <div class="flex flex-col gap-3" data-test="remote-request">
      <p class="kt-text-body text-warm-600 dark:text-warm-300">{{ t(request.page ? "remote.ask.comparePage" : "remote.ask.compare") }}</p>
      <p class="text-center font-mono text-4xl tracking-[0.3em] pl-[0.3em] py-2 font-semibold text-[var(--kg-ink-amber)]" data-number>{{ request.number }}</p>
      <p class="kt-text-caption text-warm-500 dark:text-warm-400">{{ t(request.page ? "remote.ask.meansPage" : "remote.ask.means") }}</p>
      <p v-if="remote.error" class="kt-text-caption text-[var(--kg-ink-coral)]" role="alert">{{ remote.error }}</p>
    </div>
    <template #footer>
      <div class="flex justify-end gap-2">
        <KButton :disabled="remote.busy" data-action="refuse" @click="remote.answer(request.id, false)">{{ t("remote.ask.refuse") }}</KButton>
        <KButton variant="primary" :disabled="remote.busy" data-action="allow" @click="remote.answer(request.id, true)">{{ t("remote.ask.allow") }}</KButton>
      </div>
    </template>
  </el-dialog>
</template>

<script setup>
import { computed } from "vue"
import { ElMessage } from "element-plus"

import KButton from "@/design/ActionButton.vue"
import { useSecondsLeft } from "@/features/settings/remote/useSecondsLeft"
import { useRemoteAccessStore } from "@/features/settings/remote/remoteAccess"
import { useI18n } from "@/platform/i18n/i18n"
import "@/platform/i18n/settingsTexts"

/** Asks at the computer whether a device or page that brought the code may use it. Closing it leaves the answer for later. */
const props = defineProps({ request: { type: Object, required: true } })

const { t } = useI18n()
const remote = useRemoteAccessStore()

const name = computed(() => props.request.page || props.request.device || t("remote.device.unknown"))

function later() {
  remote.postpone(props.request.id)
  ElMessage.info(t("remote.ask.later"))
}
useSecondsLeft((status) => status?.request?.seconds_left)
</script>
