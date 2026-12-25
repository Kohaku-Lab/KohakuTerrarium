<template>
  <div class="flex flex-wrap items-center gap-x-3 gap-y-2 py-2 px-3" data-test="no-model">
    <div class="flex-1 min-w-48">
      <div class="flex items-baseline gap-2">
        <span class="font-bold kt-text-body">{{ installed ? "✓" : "✗" }}</span>
        <span class="font-semibold kt-text-body" role="status">{{ title }}</span>
      </div>
      <p v-if="!installed" class="m-0 mt-1 kt-text-caption">{{ text }}</p>
      <p v-if="reason && !missing" class="m-0 mt-1 kt-text-caption font-mono break-words opacity-80">{{ reason }}</p>
      <p v-if="error" class="m-0 mt-1 kt-text-caption break-words" role="alert">{{ error }}</p>
    </div>
    <template v-if="auth.mayChangeHost">
      <KButton v-if="!missing" size="sm" variant="primary" data-action="connect-model" @click="openSettingsSection('providers')">{{ t("chat.noModel.open") }}</KButton>
      <KButton v-else-if="!installed" size="sm" variant="primary" :disabled="state === 'running'" data-action="install-package" @click="install">{{ t(state === "running" ? "chat.noModel.package.running" : "chat.noModel.package.install", { machine }) }}</KButton>
    </template>
  </div>
</template>

<script setup>
import { computed, onMounted, ref } from "vue"

import KButton from "@/design/ActionButton.vue"
import { openSettingsSection } from "@/features/settings/store/settingsNav"
import { packagesAPI, registryAPI } from "@/platform/api/api"
import { apiErrorDetail } from "@/platform/api/apiErrors"
import { useAuthStore } from "@/platform/hosts/auth"
import { useI18n } from "@/platform/i18n/i18n"
import { missingPackage, noModelText } from "./messageError.js"

/**
 * A turn that failed because no model is connected, and the way to connect one. Where
 * `machine`, another one, only lacks the package of the model, the way is to install it there.
 */
const props = defineProps({ reason: { type: String, default: "" }, machine: { type: String, default: "" } })

const { t } = useI18n()
const auth = useAuthStore()
const state = ref("")
const error = ref("")

const missing = computed(() => (props.machine ? missingPackage(props.reason) : ""))
const installed = computed(() => state.value === "done")
const title = computed(() => {
  if (installed.value) return t("chat.noModel.package.done")
  return missing.value ? t("chat.noModel.package.title", { package: missing.value, machine: props.machine }) : t("chat.noModel.title")
})
const text = computed(() => (missing.value ? t(auth.mayChangeHost ? "chat.noModel.package.text" : "chat.noModel.package.ask") : noModelText(t, auth.mayChangeHost)))

/** The row outlives the installation: after a reload the machine may have the package. */
onMounted(async () => {
  if (!missing.value) return
  const there = await packagesAPI.list({ onNode: props.machine }).catch(() => [])
  if (!state.value && there.some((one) => one.name === missing.value)) state.value = "done"
})

async function install() {
  state.value = "running"
  error.value = ""
  try {
    await registryAPI.bring(missing.value, props.machine)
    state.value = "done"
  } catch (failure) {
    state.value = ""
    error.value = apiErrorDetail(failure)
  }
}
</script>
