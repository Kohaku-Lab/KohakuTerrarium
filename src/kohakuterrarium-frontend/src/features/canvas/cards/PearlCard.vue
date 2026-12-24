<template>
  <button v-if="host && !shownInPlace" type="button" class="pearl-card" :class="{ 'pearl-card-old': older || deleted, 'pearl-card-tall': picture }" :disabled="deleted" data-test="pearl-card" @click="host.open(creature, pearlId, version?.version_id || versionId)">
    <span v-if="picture" class="pearl-card-picture"><PearlPicture v-if="pearl" :pearl="pearl" :version-id="version?.version_id || versionId" /></span>
    <span class="pearl-card-icon"><span :class="pearlIcon(kind)" /></span>
    <span class="pearl-card-text">
      <b>{{ version?.title || title || t("pearl.name") }}</b>
      <small>{{ detail }}</small>
    </span>
    <span v-if="!deleted" class="pearl-card-open">{{ t("pearl.open") }}</span>
  </button>
</template>

<script setup>
import { computed } from "vue"

import PearlPicture from "@/features/canvas/cards/PearlPicture.vue"
import { usePearlHost } from "@/features/canvas/cards/pearlHost"
import { changeText, pearlIcon } from "@/features/canvas/cards/pearlText"
import { useI18n } from "@/platform/i18n/i18n"

/**
 * One pearl version in the chat: its title, what changed and its number, and an
 * image itself unless the chat drew it already (`surface` "chat"). A click opens
 * it on the canvas. Without `versionId` it is the latest version. One the user
 * deleted says so and opens nothing.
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
const version = computed(() => {
  if (!pearl.value) return null
  if (!props.versionId) return pearl.value.latest
  return pearl.value.versions.find((v) => v.ids.includes(props.versionId)) || null
})
// An app drawn in the chat itself needs no card for its first version.
const shownInPlace = computed(() => props.surface === "chat" && (version.value ? version.value.number === 1 : props.change?.kind === "made"))
const picture = computed(() => !deleted.value && props.kind === "image" && props.surface !== "chat" && (version.value?.change || props.change)?.kind !== "renamed")
const older = computed(() => !!version.value && version.value !== pearl.value.latest)
const detail = computed(() => {
  if (deleted.value) return t("pearl.deleted")
  const change = version.value?.change || props.change
  const changed = changeText(change, t)
  if (!version.value) return changed
  const byYou = version.value.made_by === "user" ? t("pearl.byYou") : ""
  // "First version" says its number already.
  const number = version.value.number === 1 && change?.kind === "made" ? "" : t("pearl.version", { n: version.value.number })
  return [changed, byYou, number].filter(Boolean).join(" · ")
})
</script>

<style scoped>
.pearl-card {
  display: flex;
  align-items: center;
  gap: 0.75rem;
  width: 100%;
  max-width: 32rem;
  min-height: 3.5rem;
  margin: 0.375rem 0;
  padding: 0.5rem 0.875rem 0.5rem 0.625rem;
  border: 1px solid var(--color-border, rgba(160, 160, 160, 0.3));
  border-radius: 0.75rem;
  background: var(--color-card, transparent);
  color: var(--color-text, inherit);
  text-align: left;
  cursor: pointer;
}
.pearl-card-tall {
  flex-wrap: wrap;
  padding: 0 0.875rem 0.5rem 0.625rem;
  overflow: hidden;
}
/* As high before its picture is there, so that nothing below it moves. */
.pearl-card-picture {
  display: grid;
  place-items: center;
  width: calc(100% + 1.5rem);
  height: 14rem;
  margin: 0 -0.875rem 0 -0.625rem;
  background: var(--color-surface, transparent);
}
.pearl-card-picture > img {
  max-width: 100%;
  max-height: 14rem;
  object-fit: contain;
}
.pearl-card:disabled {
  cursor: default;
}
.pearl-card:hover:not(:disabled) {
  border-color: var(--kg-edge-iolite);
}
.pearl-card-old {
  opacity: 0.72;
}
.pearl-card-icon {
  display: grid;
  flex: none;
  place-items: center;
  width: 2.25rem;
  height: 2.25rem;
  border-radius: 0.5rem;
  background: var(--kg-wash-iolite);
  color: var(--kg-ink-iolite);
  font-size: var(--kt-fs-emphasis);
}
.pearl-card-text {
  flex: 1;
  min-width: 0;
  line-height: 1.35;
}
.pearl-card-text > * {
  display: block;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.pearl-card-text b {
  display: -webkit-box;
  -webkit-box-orient: vertical;
  -webkit-line-clamp: 2;
  overflow-wrap: anywhere;
  white-space: normal;
  font-size: var(--kt-fs-body);
  font-weight: 600;
}
.pearl-card-text small {
  color: var(--color-text-muted, rgba(120, 120, 120, 0.95));
  font-size: var(--kt-fs-caption);
}
.pearl-card-open {
  flex: none;
  color: var(--kg-ink-iolite);
  font-size: var(--kt-fs-body);
}
</style>
