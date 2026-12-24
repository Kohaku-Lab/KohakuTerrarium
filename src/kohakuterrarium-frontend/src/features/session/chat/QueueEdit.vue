<template>
  <div data-test="queue-edit" class="flex-1 min-w-0 flex flex-col gap-1.5" :class="{ 'outline outline-2 outline-amber/60 rounded': dragOver }" @paste="onPaste" @dragenter="onDragEnter" @dragleave="onDragLeave" @dragover="onDragOver" @drop="onDrop">
    <div v-if="attachments.length" class="flex flex-wrap gap-1.5">
      <span v-for="(attachment, index) in attachments" :key="`${attachment.name}:${index}`" class="flex items-center gap-1.5 min-w-0 px-2 py-0.5 rounded-md bg-iolite/8 border border-iolite/20 kt-text-caption">
        <span class="shrink-0" :class="attachmentIcon(attachment)" />
        <span class="max-w-52 truncate">{{ attachment.name }}</span>
        <button class="i-carbon-close shrink-0 text-warm-400 hover:text-coral" :title="t('chat.removeAttachment', { name: attachment.name })" :aria-label="t('chat.removeAttachment', { name: attachment.name })" @click="attachments = attachments.filter((_, i) => i !== index)" />
      </span>
      <GivenNotes :attachments="attachments" :chat="chat" :tab="tab" />
    </div>
    <div class="flex items-center gap-2">
      <input ref="box" v-model="text" :readonly="draft.textRestricted" class="flex-1 min-w-0 kt-v2-b bg-transparent border border-amber/30 rounded px-2 py-0.5 kt-text-body text-warm-800 dark:text-warm-100 focus:outline-none focus:border-amber" @keydown.enter.prevent="save" @keydown.esc.stop.prevent="emit('cancel')" />
      <button class="kt-text-body text-iolite dark:text-iolite-light hover:underline shrink-0" :disabled="!!preparing" @click="save">{{ t("common.save") }}</button>
      <button class="kt-text-body text-warm-500 hover:underline shrink-0" @click="emit('cancel')">{{ v2t("composer.cancelEdit") }}</button>
    </div>
  </div>
</template>

<script setup>
import { ElMessage } from "element-plus"
import { ref } from "vue"

import { attachmentErrorText, buildEditedMessageParts, unsentFileText, contentToEditableDraft, namePastedFile } from "@/features/chat/composer/chatAttachments"
import { useGivenFiles } from "@/features/chat/composer/useGivenFiles"
import GivenNotes from "@/features/chat/composer/GivenNotes.vue"
import { attachmentIcon } from "@/features/session/chat/composerAttachments"
import { useV2T } from "@/features/session/model/v2Strings"
import { pastedPaths } from "@/platform/desktop/useDesktopFileDrop"
import { useI18n } from "@/platform/i18n/i18n"

/** The box in which a queued message is changed: its text and what goes with it. Emits `save` with the new parts, and `cancel`. */
const props = defineProps({
  message: { type: Object, required: true },
  chat: { type: Object, default: null },
  tab: { type: String, default: "" },
  // Stores a file the message cannot carry, as for `buildMessageParts`.
  saveFile: { type: Function, default: null },
})
const emit = defineEmits(["save", "cancel"])

const { t } = useI18n()
const v2t = useV2T()
const draft = contentToEditableDraft(props.message.rawContent ?? props.message.content ?? "")
const text = ref(draft.text)
const attachments = ref(draft.attachments)
const box = ref(null)
const sayError = (error) => ElMessage.error(attachmentErrorText(error, t))
const { preparing, dragOver, onPaste, onDragEnter, onDragLeave, onDragOver, onDrop } = useGivenFiles({
  box: () => box.value,
  draft: () => [text.value],
  closed: () => false,
  attach: (added) => (attachments.value = [...attachments.value, ...added]),
  onError: sayError,
  rename: namePastedFile,
  pastedText: () => (draft.textRestricted ? "" : pastedPaths()),
})

async function save() {
  if (preparing.value) return
  if (!text.value.trim() && !attachments.value.length) return emit("cancel")
  try {
    emit("save", await buildEditedMessageParts(draft.sourceContent, text.value, attachments.value, { saveFile: props.saveFile }))
  } catch (error) {
    sayError(unsentFileText(error, t) ? error : { code: "read-failed", error })
  }
}
</script>
