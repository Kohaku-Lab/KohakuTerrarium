<template>
  <button v-if="open" type="button" class="pointed-name" :title="pointedFile(attachment.existingPart)?.place?.text || t('pearl.open')" data-test="pointed-name" @click="open()">{{ attachment.name }}</button>
  <span v-else class="pointed-name">{{ attachment.name }}</span>
</template>

<script setup>
import { pointedFile } from "@/features/canvas/pointing/fileReference"
import { isPointing } from "@/features/canvas/pointing/pointing"
import { usePointedPlace } from "@/features/canvas/pointing/usePointedPlace"
import { useI18n } from "@/platform/i18n/i18n"

/** The name of an attachment in the draft; when it points at something, a press goes there. */
const props = defineProps({
  attachment: { type: Object, required: true },
  // The conversation of the draft.
  tab: { type: String, default: "" },
})

const { t } = useI18n()
const open = usePointedPlace(
  () => (isPointing(props.attachment.existingPart) ? props.attachment.existingPart : null),
  () => props.tab,
)
</script>

<style scoped>
.pointed-name {
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  unicode-bidi: plaintext;
  white-space: nowrap;
}
button.pointed-name {
  padding: 0;
  text-align: left;
  color: var(--kg-ink-iolite);
}
button.pointed-name:hover {
  text-decoration: underline;
}
</style>
