<template>
  <div v-if="commands.length" class="text-warm-600 dark:text-warm-400" data-test="commands-stay">
    {{ t("change.byCommand", { n: commands.length }) }}
    <code v-for="command in commands.slice(0, FEW)" :key="command" class="block truncate" :title="signsShown(command)">{{ signsShown(command) }}</code>
    <code v-if="commands.length > FEW">+{{ commands.length - FEW }}</code>
  </div>
</template>

<script setup>
import { signsShown } from "@/design/format/signs"
import { useI18n } from "@/platform/i18n/i18n"

/** Says that what `commands` changed in files is not known, and so stays. */
defineProps({ commands: { type: Array, required: true } })

const FEW = 5
const { t } = useI18n()
</script>
