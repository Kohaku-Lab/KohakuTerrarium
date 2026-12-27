<template>
  <ChatCard v-if="host && !shownInPlace" :icon="pearlIcon(kind)" :title="version?.title || title || t('pearl.name')" :detail="detail" :old="older || deleted" :disabled="deleted && !returnable" :action="returnable ? t('toast.undo') : ''" data-test="pearl-card" @click="act">
    <template v-if="picture" #picture><PearlPicture v-if="pearl" :pearl="pearl" :version-id="version?.version_id || versionId" /></template>
  </ChatCard>
</template>

<script setup>
import { computed } from "vue"

import ChatCard from "@/features/canvas/cards/ChatCard.vue"
import PearlPicture from "@/features/canvas/cards/PearlPicture.vue"
import { usePearlHost } from "@/features/canvas/cards/pearlHost"
import { changeText, pearlIcon } from "@/features/canvas/cards/pearlText"
import { useI18n } from "@/platform/i18n/i18n"

/**
 * One pearl version in the chat: its title, what changed and its number, and an
 * image itself unless the chat drew it already (`surface` "chat"). A click opens
 * it on the canvas. Without `versionId` it is the latest version. One the user
 * deleted says so, and a click brings it back while its content is kept.
 */
const props = defineProps({
  tab: { type: String, default: "" },
  pearlId: { type: String, required: true },
  versionId: { type: String, default: "" },
  kind: { type: String, default: "page" },
  title: { type: String, default: "" },
  surface: { type: String, default: "canvas" },
  change: { type: Object, default: null },
})

const { t } = useI18n()
const host = usePearlHost()
const creature = computed(() => host?.creatureOf(props.tab) || "")
const pearl = computed(() => host?.store.find(creature.value, props.pearlId) || null)
const deleted = computed(() => !pearl.value && !!host?.store.isDeleted(creature.value, props.pearlId))
const returnable = computed(() => deleted.value && !!host?.canReturn?.(creature.value, props.pearlId))
const version = computed(() => {
  if (!pearl.value) return null
  if (!props.versionId) return pearl.value.latest
  return pearl.value.versions.find((v) => v.ids.includes(props.versionId)) || null
})
// An app drawn in the chat itself needs no card for its first version.
const shownInPlace = computed(() => props.surface === "chat" && (version.value ? version.value.number === 1 : props.change?.kind === "made"))
const picture = computed(() => !deleted.value && props.kind === "image" && props.surface !== "chat" && (version.value?.change || props.change)?.kind !== "renamed")
const older = computed(() => !!version.value && version.value !== pearl.value.latest)
function act() {
  if (deleted.value) return host.bringBack(creature.value, props.pearlId)
  host.open(creature.value, props.pearlId, version.value?.version_id || props.versionId)
}
const detail = computed(() => {
  if (deleted.value) return t("pearl.deleted")
  const change = version.value?.change || props.change
  const changed = changeText(change, t)
  if (!version.value) return changed
  const by = version.value.by || (version.value.made_by === "user" ? t("pearl.byYou") : "")
  // "First version" says its number already.
  const number = version.value.number === 1 && change?.kind === "made" ? "" : t("pearl.version", { n: version.value.number })
  return [changed, by, number].filter(Boolean).join(" · ")
})
</script>
