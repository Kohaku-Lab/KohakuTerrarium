<template>
  <p v-if="way?.stop_other" class="kt-text-caption break-words text-amber-shadow dark:text-amber-light" data-shared-address>{{ t(way.id === "ngrok" ? "remote.shared.ngrok" : "remote.shared", { command: way.stop_other }) }}</p>
</template>

<script setup>
import { useI18n } from "@/platform/i18n/i18n"

/** Says that `kt mcp-serve` has the address of a way open too, and how to stop it. */
defineProps({ way: { type: Object, default: null } })

const { t } = useI18n()
</script>
