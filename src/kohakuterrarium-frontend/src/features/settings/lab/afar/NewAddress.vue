<template>
  <div class="flex flex-col gap-2 py-1" data-test="new-address">
    <p class="m-0 kt-text-caption text-warm-500">{{ t("afar.paired.moved") }}</p>
    <CommandLine :command="command" />
  </div>
</template>

<script setup>
import CommandLine from "@/features/accounts/hosts/fields/CommandLine.vue"
import { useI18n } from "@/platform/i18n/i18n"

/** Under a paired computer that looks for this one at an address of before: the line that tells it the new one. */
defineProps({ command: { type: String, required: true } })

const { t } = useI18n()
</script>
