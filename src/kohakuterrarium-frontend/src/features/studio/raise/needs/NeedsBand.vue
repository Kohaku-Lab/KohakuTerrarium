<template>
  <div v-if="missing.length" class="kt-v2-line shrink-0 px-4 py-3 border-b flex flex-col gap-2" data-test="needs-band">
    <p class="flex items-center gap-2 kt-text-body text-warm-800 dark:text-warm-100"><span class="i-carbon-password shrink-0 text-warm-500" aria-hidden="true" />{{ t("raise.needs.title") }}</p>
    <NeedsForm v-if="auth.mayChangeHost" :needs="missing" :give="give" />
    <p v-else class="kt-text-caption text-warm-500">{{ t("raise.needs.ask", { names: missing.map((one) => one.name).join(", ") }) }}</p>
  </div>
</template>

<script setup>
import { computed } from "vue"

import NeedsForm from "@/features/studio/raise/needs/NeedsForm.vue"
import { useAuthStore } from "@/platform/hosts/auth"
import { useI18n } from "@/platform/i18n/i18n"

/** Above a conversation: what the creature needs from the user and has not got yet. */
const props = defineProps({
  /** `[{name, secret, given}]` */
  needs: { type: Array, default: () => [] },
  give: { type: Function, required: true },
})

const { t } = useI18n()
const auth = useAuthStore()
const missing = computed(() => props.needs.filter((one) => !one.given))
</script>
