<template>
  <div class="kt-v2-composer-model min-w-0" :title="channel ? t('composer.modelChannel') : ''" data-test="v2-composer-model" data-name-holder data-control="session.model">
    <ModelSwitcherShared />
  </div>
</template>

<script setup>
import { computed } from "vue"

import ModelSwitcherShared from "@/features/models/switcher/ModelSwitcherShared.vue"
import { bindModelPanel } from "@/features/session/models/bindModelPanel"
import { useSessionV2 } from "@/features/session/model/sessionContext"
import { useV2T } from "@/platform/i18n/sessionTexts"
import { onLayoutEvent, LAYOUT_EVENTS } from "@/state/palette/layoutEvents"

/**
 * The composer's model pill: the shared model picker bound to the creature
 * whose conversation is open. A channel conversation has no single model,
 * so the pill is disabled there.
 */
const props = defineProps({ tabKey: { type: String, default: null } })
const t = useV2T()
const session = useSessionV2()

const tab = computed(() => props.tabKey || "")
const channel = computed(() => tab.value.startsWith("ch:"))

/** A request may name the session and the conversation it is for. */
const asksForMe = ({ detail }) => (!detail?.instanceId || detail.instanceId === session.instanceId.value) && tab.value === (detail?.tab || session.chat.activeTab)

bindModelPanel({
  tab: () => tab.value,
  onOpenRequest: (callback) => onLayoutEvent(LAYOUT_EVENTS.MODEL_CONFIG_OPEN, (event) => asksForMe(event) && callback(event)),
})
</script>

<style scoped>
.kt-v2-composer-model :deep(.model-pill) {
  min-width: 0;
  max-width: none;
  min-height: 1.75rem;
  padding: 0.1rem 0.5rem;
  gap: 0.35rem;
  border-color: transparent;
  border-radius: 0.5rem;
  color: var(--kc-idle);
}
.kt-v2-composer-model :deep(.model-pill:hover:not(.is-disabled)) {
  color: var(--kc-text);
}
[data-gone~="titles"] .kt-v2-composer-model :deep(.model-pill-options),
[data-gone~="options"] .kt-v2-composer-model :deep(.model-pill-options-short) {
  display: none;
}
[data-gone~="titles"]:not([data-gone~="options"]) .kt-v2-composer-model :deep(.model-pill-options-short) {
  display: inline;
}
</style>
