<template>
  <button type="button" class="chat-card" :class="{ 'chat-card-old': old, 'chat-card-tall': $slots.picture }" :disabled="disabled">
    <span v-if="$slots.picture" class="chat-card-picture"><slot name="picture" /></span>
    <span class="chat-card-icon"><span :class="icon" /></span>
    <span class="chat-card-text">
      <b>{{ title }}</b>
      <small>{{ detail }}</small>
    </span>
    <span v-if="!disabled" class="chat-card-open">{{ action || t("pearl.open") }}</span>
  </button>
</template>

<script setup>
import { useI18n } from "@/platform/i18n/i18n"

/** A card in the chat for something that opens beside it: a pearl, or a screen. Slot `picture`: what it shows. `action` is what a click does when that is not opening. */
defineProps({
  icon: { type: String, default: "" },
  title: { type: String, default: "" },
  detail: { type: String, default: "" },
  old: { type: Boolean, default: false },
  disabled: { type: Boolean, default: false },
  action: { type: String, default: "" },
})

const { t } = useI18n()
</script>

<style scoped>
.chat-card {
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
.chat-card-tall {
  flex-wrap: wrap;
  padding: 0 0.875rem 0.5rem 0.625rem;
  overflow: hidden;
}
/* As high before its picture is there, so that nothing below it moves. */
.chat-card-picture {
  display: grid;
  place-items: center;
  width: calc(100% + 1.5rem);
  height: 14rem;
  margin: 0 -0.875rem 0 -0.625rem;
  background: var(--color-surface, transparent);
}
.chat-card-picture > :slotted(*) {
  max-width: 100%;
  max-height: 14rem;
  object-fit: contain;
}
.chat-card:disabled {
  cursor: default;
}
.chat-card:hover:not(:disabled) {
  border-color: var(--kg-edge-iolite);
}
.chat-card-old {
  opacity: 0.72;
}
.chat-card-icon {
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
.chat-card-text {
  flex: 1;
  min-width: 0;
  line-height: 1.35;
}
.chat-card-text > * {
  display: block;
  overflow: hidden;
  text-overflow: ellipsis;
  unicode-bidi: plaintext;
  white-space: nowrap;
}
.chat-card-text b {
  display: -webkit-box;
  -webkit-box-orient: vertical;
  -webkit-line-clamp: 2;
  overflow-wrap: anywhere;
  white-space: normal;
  font-size: var(--kt-fs-body);
  font-weight: 600;
}
.chat-card-text small {
  color: var(--color-text-muted, rgba(120, 120, 120, 0.95));
  font-size: var(--kt-fs-caption);
}
.chat-card-open {
  flex: none;
  color: var(--kg-ink-iolite);
  font-size: var(--kt-fs-body);
}
</style>
