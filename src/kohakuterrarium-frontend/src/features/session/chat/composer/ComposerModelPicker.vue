<template>
  <div class="kt-v2-composer-model min-w-0" :title="channel ? t('composer.modelChannel') : ''" data-test="v2-composer-model" data-name-holder data-control="session.model">
    <ModelSwitcherShared />
  </div>
</template>

<script setup>
import { computed, watch } from "vue"

import ModelSwitcherShared from "@/features/models/switcher/ModelSwitcherShared.vue"
import { provideModelSwitcherContext } from "@/features/models/switcher/modelSwitcherContext"
import { useCreatureKeys } from "@/features/models/keys/useCreatureKeys"
import { usePictures } from "@/features/models/pictures/usePictures"
import { creatureNameFor } from "@/state/sessions/members/creatureKeys"
import { useSessionV2 } from "@/features/session/model/sessionContext"
import { useV2T } from "@/platform/i18n/sessionTexts"
import { switchCreatureModel } from "@/features/session/phone/switchCreatureModel"
import { useModelInventory } from "@/features/models/inventory/useModelInventory"
import { useHostsStore } from "@/platform/hosts/hosts"
import { useI18n } from "@/platform/i18n/i18n"
import { onLayoutEvent, LAYOUT_EVENTS } from "@/state/palette/layoutEvents"
import { useForNewCreatures } from "@/features/models/choice/forNewCreatures"
import { accessOf } from "@/features/models/inventory/modelAccess"

/**
 * The composer's model pill: the shared model picker bound to the creature
 * whose conversation is open. A channel conversation has no single model,
 * so the pill is disabled there.
 */
const props = defineProps({ tabKey: { type: String, default: null } })
const t = useV2T()
const app = useI18n()
const session = useSessionV2()
const chat = session.chat
const hosts = useHostsStore()

const tab = computed(() => props.tabKey || "")
const channel = computed(() => tab.value.startsWith("ch:"))
const creatureName = computed(() => (tab.value && !channel.value ? creatureNameFor(tab.value, chat._rootSourceName) : ""))
const creature = computed(() => (session.instance.value?.creatures || []).find((c) => c.name === creatureName.value) || null)

const currentModel = computed(() => {
  const live = chat.modelByTab?.[tab.value]
  return live?.llmName || live?.model || creature.value?.llm_name || creature.value?.model || ""
})

const liveInfo = computed(() => chat.modelByTab?.[tab.value] || {})
const currentMaxContext = computed(() => liveInfo.value.maxContext || creature.value?.max_context || 0)
const currentContextWindow = computed(() => liveInfo.value.contextWindow || creature.value?.context_window || null)

/** A request may name the session and the conversation it is for. */
const asksForMe = ({ detail }) => (!detail?.instanceId || detail.instanceId === session.instanceId.value) && tab.value === (detail?.tab || chat.activeTab)

async function switchModel({ selector }) {
  if (!session.sessionId.value || !creature.value) throw Error("Open a creature's chat first")
  return switchCreatureModel(session, creatureName.value, selector)
}

provideModelSwitcherContext({
  instance: session.instance,
  isTerrarium: computed(() => false),
  targetOptions: computed(() => []),
  selectedTarget: computed(() => (creature.value ? creatureName.value : null)),
  currentModel,
  noModel: computed(() => (chat.machineAwayAt?.(tab.value) ? app.t("switcher.awayModel") : "")),
  currentMaxContext,
  currentContextWindow,
  modelAccess: computed(() => accessOf(creature.value)),
  selectTarget: () => {},
  switchModel,
  pictures: usePictures(
    () => session.sessionId.value,
    () => (creature.value ? creatureName.value : ""),
  ),
  keys: useCreatureKeys(
    () => session.sessionId.value,
    () => (creature.value ? creatureName.value : ""),
    () => currentModel.value,
  ),
  forNew: useForNewCreatures,
  inventory: useModelInventory(),
  onHostChange: (callback) => watch(() => hosts.activeHostId, callback),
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
