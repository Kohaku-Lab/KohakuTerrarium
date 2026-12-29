<template>
  <el-dialog :model-value="true" :title="t(request.machine ? 'afar.ask.title' : 'remote.ask.title', { name })" width="26rem" :close-on-click-modal="false" :before-close="later" align-center append-to-body>
    <div class="flex flex-col gap-3" data-test="remote-request">
      <p class="kt-text-body text-warm-600 dark:text-warm-300">{{ t(texts.compare) }}</p>
      <p class="text-center font-mono text-4xl tracking-[0.3em] pl-[0.3em] py-2 font-semibold text-[var(--kg-ink-amber)]" data-number>{{ request.number }}</p>
      <p class="kt-text-caption text-warm-500">{{ t(texts.means) }}</p>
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
import { useRemoteAccessStore } from "@/state/remote/remoteAccess"
import { useI18n } from "@/platform/i18n/i18n"
import "@/platform/i18n/settingsTexts"

/** Asks whether a device, page or machine that brought the code may use it. Closing it leaves the answer for later. */
const props = defineProps({ request: { type: Object, required: true } })

const { t } = useI18n()
const remote = useRemoteAccessStore()

const name = computed(() => props.request.page || props.request.device || t("remote.device.unknown"))

const texts = computed(() => {
  if (props.request.machine) return { compare: "afar.ask.compare", means: "afar.ask.means", later: "afar.ask.later" }
  if (props.request.page) return { compare: "remote.ask.comparePage", means: "remote.ask.meansPage", later: "remote.ask.later" }
  return { compare: "remote.ask.compare", means: "remote.ask.means", later: "remote.ask.later" }
})

function later() {
  remote.postpone(props.request.id)
  ElMessage.info(t(texts.value.later))
}
useSecondsLeft((status) => status?.request?.seconds_left)
</script>
