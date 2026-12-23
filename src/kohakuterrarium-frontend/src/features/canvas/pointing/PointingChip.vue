<template>
  <component :is="open ? 'button' : 'span'" :type="open ? 'button' : null" class="pointing-chip" :class="open ? 'pointing-chip-open' : ''" :title="open ? t('pearl.open') : null" data-test="pointing-chip" @click="open?.()"
    ><span class="i-carbon-touch-1 shrink-0" aria-hidden="true" /><span class="truncate">{{ part.file.name }}</span></component
  >
</template>

<script setup>
import { computed } from "vue"

import { usePearlHost } from "@/features/canvas/cards/pearlHost"
import { pointedPearl } from "@/features/canvas/pointing/pointing"
import { useI18n } from "@/platform/i18n/i18n"

/** What a message points at on the canvas; a press opens it there while the session still has it. */
const props = defineProps({
  part: { type: Object, required: true },
  // The conversation the message is in.
  tab: { type: String, default: "" },
})

const { t } = useI18n()
const host = usePearlHost()
const open = computed(() => {
  const said = pointedPearl(props.part)
  if (!host || !said) return null
  const creature = host.creatureOf(props.tab)
  const pearl = host.store.find(creature, said.id)
  if (!pearl) return null
  const version = pearl.versions.find((one) => one.number === said.number)
  return () => host.open(creature, said.id, version?.version_id || "")
})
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
  font-size: 0.75rem;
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
