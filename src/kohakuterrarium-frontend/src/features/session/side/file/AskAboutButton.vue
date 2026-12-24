<template>
  <span class="kt-ask-about" @mousedown.prevent>
    <button type="button" class="kt-ask-about__one" :title="keys" data-test="ask-about" @click="$emit('ask')"><span class="i-carbon-chat" aria-hidden="true" />{{ t("reference.askThis") }}</button>
    <template v-if="!inRoom">
      <button v-for="what in SAYS" :key="what" type="button" class="kt-ask-about__one" :title="t('reference.sendsNow')" :data-test="`ask-${what}`" @click="$emit('say', t(`reference.${what}Said`))">{{ t(`reference.${what}`) }}</button>
    </template>
  </span>
</template>

<script setup>
import { computed } from "vue"

import { useSessionV2 } from "@/features/session/model/sessionContext"
import { useI18n } from "@/platform/i18n/i18n"

/**
 * The buttons beside marked lines; a press on them leaves the mark where it is.
 * `ask` is for the draft, `say` brings the words to send at once. A channel has
 * `ask` only: there the user says first who is meant. `keys` is the shortcut of `ask`.
 */
defineProps({ keys: { type: String, default: undefined } })
defineEmits(["ask", "say"])

const SAYS = ["fix", "explain"]
const { t } = useI18n()
const ctx = useSessionV2()
const inRoom = computed(() => {
  const { chat } = ctx
  const shown = chat.secondTab && ctx.secondFocused?.value ? chat.secondTab : chat.activeTab
  return !!shown?.startsWith("ch:")
})
</script>

<style scoped>
.kt-ask-about {
  display: inline-flex;
  height: 1.75rem;
  margin-block: 0.25rem;
  border: 1px solid var(--kg-edge-iolite);
  border-radius: 0.5rem;
  background: var(--kg-card);
  overflow: hidden;
  box-shadow: 0 2px 8px rgb(0 0 0 / 0.18);
}
.kt-ask-about__one {
  display: inline-flex;
  align-items: center;
  gap: 0.375rem;
  padding: 0 0.625rem;
  border: 0;
  background: none;
  color: var(--kg-ink-iolite);
  font-family: var(--font-sans, system-ui, sans-serif);
  font-size: var(--kt-fs-caption);
  font-weight: 500;
  white-space: nowrap;
  cursor: pointer;
}
.kt-ask-about__one + .kt-ask-about__one {
  border-inline-start: 1px solid var(--kg-edge-iolite);
}
.kt-ask-about__one:hover {
  background: var(--kg-wash-iolite);
}
@media (pointer: coarse) {
  .kt-ask-about {
    height: 2.75rem;
  }
  .kt-ask-about__one {
    padding: 0 0.875rem;
  }
}
</style>
