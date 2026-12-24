<template>
  <div class="flex flex-wrap items-center gap-x-3 gap-y-2 py-2 px-3" data-test="no-model">
    <div class="flex-1 min-w-48">
      <div class="flex items-baseline gap-2">
        <span class="font-bold kt-text-body">&#x2717;</span>
        <span class="font-semibold kt-text-body">{{ t("chat.noModel.title") }}</span>
      </div>
      <p class="m-0 mt-1 kt-text-caption">{{ noModelText(t, auth.mayChangeHost) }}</p>
      <p v-if="reason" class="m-0 mt-1 kt-text-caption font-mono break-words opacity-80">{{ reason }}</p>
    </div>
    <KButton v-if="auth.mayChangeHost" size="sm" variant="primary" data-action="connect-model" @click="openSettingsSection('providers')">{{ t("chat.noModel.open") }}</KButton>
  </div>
</template>

<script setup>
import KButton from "@/design/ActionButton.vue"
import { openSettingsSection } from "@/features/settings/store/settingsNav"
import { useAuthStore } from "@/platform/hosts/auth"
import { useI18n } from "@/platform/i18n/i18n"
import { noModelText } from "./messageError.js"

/** A turn that failed because no model is connected, and the way to connect one. */
defineProps({ reason: { type: String, default: "" } })

const { t } = useI18n()
const auth = useAuthStore()
</script>
