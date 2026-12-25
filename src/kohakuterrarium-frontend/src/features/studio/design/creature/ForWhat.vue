<template>
  <OneLine class="kt-text-caption text-center" :value="creature.config.description || ''" :empty="t('design.unsaid')" :label="t('design.unsaid.write')" test-id="design-about" @change="(said) => creature.patch('description', said || undefined)" />
</template>

<script setup>
import OneLine from "@/features/studio/design/text/OneLine.vue"
import { useDesign } from "@/features/studio/design/useDesign"
import { useI18n } from "@/platform/i18n/i18n"

/** What the creature is for. Lists and the start of a session show it. */
const { t } = useI18n()
const { creature } = useDesign()
</script>
