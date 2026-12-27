<template>
  <component :is="open ? 'button' : 'span'" :type="open ? 'button' : null" class="pointing-chip" :class="open ? 'pointing-chip-open' : ''" :title="file?.place?.text || (open ? t('pearl.open') : null)" data-test="pointing-chip" @click="open?.()"
    ><span :class="file ? 'i-carbon-code' : 'i-carbon-touch-1'" class="shrink-0" aria-hidden="true" /><span class="truncate">{{ signsShown(part.file.name) }}</span></component
  >
</template>

<script setup>
import { signsShown } from "@/design/format/signs"
import { computed } from "vue"

import { pointedFile } from "@/features/files/reference/fileReference"
import { usePointedPlace } from "@/features/canvas/pointing/usePointedPlace"
import { useI18n } from "@/platform/i18n/i18n"

/** What a message points at, a place in a pearl or a file; a press goes there while the session still has it. */
const props = defineProps({
  part: { type: Object, required: true },
  // The conversation the message is in.
  tab: { type: String, default: "" },
})

const { t } = useI18n()
const file = computed(() => pointedFile(props.part))
const open = usePointedPlace(
  () => props.part,
  () => props.tab,
)
</script>

<style scoped>
.pointing-chip {
  display: inline-flex;
  align-items: center;
  gap: 0.375rem;
  max-width: 100%;
  min-height: 1.625rem;
  padding: 0 0.625rem;
  border-radius: 999px;
  background: var(--kg-wash-iolite);
  color: var(--kg-ink-iolite);
  font-size: var(--kt-fs-caption);
  text-align: left;
}
.pointing-chip-open {
  cursor: pointer;
}
.pointing-chip-open:hover {
  text-decoration: underline;
}
@media (pointer: coarse) {
  .pointing-chip-open {
    min-height: 2.25rem;
  }
}
</style>
