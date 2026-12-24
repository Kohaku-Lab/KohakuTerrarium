<template>
  <div class="flex flex-wrap items-center gap-x-3 gap-y-2 py-2 px-3" data-test="refused">
    <div class="flex-1 min-w-48">
      <div class="flex items-baseline gap-2">
        <span class="font-bold kt-text-body">&#x2717;</span>
        <span class="font-semibold kt-text-body">{{ errorTitle(t, message) }}</span>
      </div>
      <p class="m-0 mt-1 kt-text-caption">{{ text }}</p>
      <p v-if="refusal.said" class="m-0 mt-1 kt-text-caption font-mono break-words opacity-80">{{ t("chat.refused.said", { service: refusal.service, said: refusal.said }) }}</p>
    </div>
    <div v-if="buttons.length" class="flex flex-wrap gap-2">
      <KButton v-for="(button, i) in buttons" :key="button.name" size="sm" :variant="i ? 'secondary' : 'primary'" :data-action="`refused-${button.name}`" @click="button.run">{{ t(`chat.refused.${button.name}`) }}</KButton>
    </div>
  </div>
</template>

<script setup>
import { computed, inject } from "vue"

import KButton from "@/design/ActionButton.vue"
import { openSettingsSection } from "@/features/settings/store/settingsNav"
import { useAuthStore } from "@/platform/hosts/auth"
import { useI18n } from "@/platform/i18n/i18n"
import { errorTitle, refusalText } from "./messageError.js"
import { AFTER_REFUSAL, refusalSteps } from "./refusal.js"

/** A turn that ended because the service of its model refused, and the ways out of it. */
const props = defineProps({ message: { type: Object, required: true } })

const { t, locale } = useI18n()
const auth = useAuthStore()
const ways = inject(AFTER_REFUSAL, {})
const refusal = computed(() => props.message.refusal)
const text = computed(() => refusalText(t, props.message, locale.value, { mayChange: auth.mayChangeHost, goesOn: !!ways.model }))

const runs = {
  open: () => openSettingsSection("providers", { anchor: `provider:${refusal.value.provider}` }),
  pay: () => window.open(refusal.value.page, "_blank", "noopener"),
  model: () => ways.model?.(),
  compact: () => ways.compact?.(),
}
const buttons = computed(() =>
  refusalSteps(refusal.value)
    .filter((name) => (name === "open" ? auth.mayChangeHost : name === "pay" || ways[name]))
    .map((name) => ({ name, run: runs[name] })),
)
</script>
