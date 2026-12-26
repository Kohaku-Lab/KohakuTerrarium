<template>
  <div class="kt-chat-composer" data-bottom-bar :class="{ 'is-dragging': dragOver }" @dragenter.prevent="onDragEnter" @dragleave.prevent="onDragLeave" @dragover.prevent @drop.prevent.stop="onDrop">
    <div v-if="showAttachmentActions && attachments.length" class="kt-chat-composer__attachments">
      <span v-for="(attachment, index) in attachments" :key="attachment.id || `${attachment.name}:${index}`" class="kt-chat-composer__chip">
        <slot name="attachment-icon" :attachment="attachment"
          ><span aria-hidden="true">{{ attachment.kind === "image" ? "▧" : "▤" }}</span></slot
        >
        <slot name="attachment-name" :attachment="attachment"
          ><span class="kt-chat-composer__name">{{ attachment.name }}</span></slot
        >
        <span v-if="attachment.file" class="kt-chat-composer__size">{{ formatBytes(attachment.file.size) }}</span>
        <button type="button" :aria-label="label('removeAttachment', { name: attachment.name })" :disabled="disabled" @click="removeAttachment(index)"><slot name="remove-icon">×</slot></button>
      </span>
    </div>
    <slot v-if="showAttachmentActions && attachments.length" name="attachments-note" />

    <div class="kt-chat-composer__shell" :class="{ 'is-active': active, 'is-stacked': !!$slots.toolbar, 'is-desktop': !compactMode }" @mousedown.self.prevent>
      <template v-if="showAttachmentActions">
        <input ref="imageInput" class="kt-chat-composer__file-input" type="file" accept="image/*" multiple :disabled="disabled" @change="onFileChange($event, 'image')" />
        <input ref="fileInput" class="kt-chat-composer__file-input" type="file" multiple :disabled="disabled" @change="onFileChange($event, 'file')" />
      </template>

      <slot name="suggestions" />
      <textarea ref="textarea" data-region-start :value="modelValue" rows="1" :placeholder="placeholder" :aria-label="label('message', {}, placeholder || 'Message')" :aria-autocomplete="ariaAutocomplete" :aria-expanded="ariaExpanded" :aria-controls="ariaControls" :aria-activedescendant="ariaActivedescendant" :role="inputRole" :disabled="disabled" @input="onInput" @keydown="onKeydown" @paste="onPaste" @focus="onFocus" @blur="onBlur" />
      <slot name="after-input" />

      <button v-if="showAttachmentActions && hostAttach" type="button" class="kt-chat-composer__action--attach" :aria-label="label('attach', {}, 'Attach')" :title="label('attach', {}, 'Attach')" :disabled="disabled" @click="$emit('attach')"><slot name="more-icon">＋</slot></button>
      <button v-else-if="showAttachmentActions && compactMode && active" type="button" class="kt-chat-composer__action--more" :aria-label="label('moreActions')" :title="label('moreActions')" :disabled="disabled" @click="secondaryOpen = !secondaryOpen"><slot name="more-icon">＋</slot></button>
      <template v-else-if="showAttachmentActions">
        <button type="button" class="kt-chat-composer__action--file" :aria-label="label('attachFile')" :title="label('attachFile')" :disabled="disabled" @click="openFile"><slot name="file-icon">＋</slot></button>
        <button type="button" class="kt-chat-composer__action--image" :aria-label="label('attachImage')" :title="label('attachImage')" :disabled="disabled" @click="openImage"><slot name="image-icon">▧</slot></button>
      </template>
      <SpeakButton v-if="listens" :disabled="disabled" @heard="writeHeard" />
      <div v-if="$slots.toolbar" class="kt-chat-composer__toolbar"><slot name="toolbar" /></div>

      <template v-if="showContextActions && !(compactMode && active)">
        <button type="button" class="kt-chat-composer__action--compact" :aria-label="label('compact')" :title="label('compact')" :disabled="disabled || contextActionsDisabled" @click="$emit('compact')"><slot name="compact-icon">⇤</slot></button>
        <button type="button" class="kt-chat-composer__action--clear" :aria-label="label('clear')" :title="label('clear')" :disabled="disabled || contextActionsDisabled" @click="$emit('clear')"><slot name="clear-icon">⌫</slot></button>
      </template>
      <button v-if="processing" type="button" class="kt-chat-composer__primary is-stop" :aria-label="label('stop')" :title="label('stop')" :disabled="disabled && !allowInterruptWhenDisabled" @mousedown.prevent @click="$emit('interrupt')"><slot name="stop-icon">■</slot></button>
      <button v-if="!processing || canSubmit" type="button" class="kt-chat-composer__primary" :aria-label="label('send')" :title="label('send')" :disabled="disabled || !canSubmit" @mousedown.prevent @click="submit"><slot name="send-icon">➤</slot></button>

      <template v-if="compactMode && secondaryOpen">
        <div class="kt-chat-composer__menu-backdrop" @click="secondaryOpen = false" />
        <div class="kt-chat-composer__menu" @click.stop>
          <button type="button" class="kt-chat-composer__action--file" :aria-label="label('attachFile')" @click="secondaryAction(openFile)">
            <slot name="file-icon">＋</slot><span>{{ label("attachFile") }}</span>
          </button>
          <button type="button" class="kt-chat-composer__action--image" :aria-label="label('attachImage')" @click="secondaryAction(openImage)">
            <slot name="image-icon">▧</slot><span>{{ label("attachImage") }}</span>
          </button>
          <button v-if="showContextActions" type="button" class="kt-chat-composer__action--compact" :aria-label="label('compact')" :disabled="disabled || contextActionsDisabled" @click="secondaryAction(() => $emit('compact'))"><slot name="compact-icon">⇤</slot></button>
          <button v-if="showContextActions" type="button" class="kt-chat-composer__action--clear" :aria-label="label('clear')" :disabled="disabled || contextActionsDisabled" @click="secondaryAction(() => $emit('clear'))"><slot name="clear-icon">⌫</slot></button>
        </div>
      </template>
    </div>
  </div>
</template>

<script setup>
import { computed, nextTick, ref, watch } from "vue"

import { buildMessageParts, formatBytes } from "./chatAttachments.js"
import { shouldSendOnEnter } from "../../../platform/keyboard/sendOnEnter.js"
import { useGivenFiles } from "./useGivenFiles.js"
import { fitToText } from "../../../platform/keyboard/fitToText.js"
import SpeakButton from "./SpeakButton.vue"
import { phoneListens } from "../../../platform/device/phoneApp.js"
import "./chat-composer.css"

const props = defineProps({
  modelValue: { type: String, default: "" },
  processing: { type: Boolean, default: false },
  disabled: { type: Boolean, default: false },
  allowInterruptWhenDisabled: { type: Boolean, default: false },
  compactMode: { type: Boolean, default: false },
  // Null derives Enter behavior from compact/touch mode; a boolean overrides it.
  sendOnEnter: { type: Boolean, default: null },
  showContextActions: { type: Boolean, default: true },
  contextActionsDisabled: { type: Boolean, default: false },
  showAttachmentActions: { type: Boolean, default: true },
  // One button that emits `attach`: the host asks what to attach and calls `addFiles`.
  hostAttach: { type: Boolean, default: false },
  touch: { type: Boolean, default: false },
  managedSubmit: { type: Boolean, default: false },
  attachments: { type: Array, default: () => [] },
  maxAttachmentBytes: { type: Number, default: undefined },
  maxImageBytes: { type: Number, default: undefined },
  attachmentTransform: { type: Function, default: null },
  // Resolves the text a file paste inserts at the caret instead of attaching; "" attaches.
  pastedFilesText: { type: Function, default: null },
  // Identifies the host draft for pending file-paste resolution.
  pasteContext: { type: String, default: "" },
  placeholder: { type: String, default: "" },
  labels: { type: Object, default: () => ({}) },
  ariaAutocomplete: { type: String, default: undefined },
  ariaExpanded: { type: [Boolean, String], default: undefined },
  ariaControls: { type: String, default: undefined },
  ariaActivedescendant: { type: String, default: undefined },
  inputRole: { type: String, default: undefined },
})
const emit = defineEmits(["update:modelValue", "submit", "interrupt", "update:attachments", "attach", "remove", "compact", "clear", "error", "input", "keydown", "focus", "blur", "paste", "drag-state"])
const textarea = ref(null)
const imageInput = ref(null)
const fileInput = ref(null)
const focused = ref(false)
const secondaryOpen = ref(false)
const active = computed(() => focused.value || props.modelValue.length > 0)
const {
  preparing,
  dragOver,
  addFiles,
  onPaste: takePaste,
  onDragEnter,
  onDragLeave,
  onDrop,
} = useGivenFiles({
  box: () => textarea.value,
  draft: () => [props.modelValue, props.pasteContext],
  closed: () => props.disabled,
  attach: (added) => emit("update:attachments", [...props.attachments, ...added]),
  onError: (error) => emit("error", error),
  rename: (...file) => props.attachmentTransform?.(...file),
  pastedText: (files) => props.pastedFilesText?.(files),
  limits: () => ({ maxAttachmentBytes: props.maxAttachmentBytes, maxImageBytes: props.maxImageBytes }),
})
watch(dragOver, (over) => emit("drag-state", over), { flush: "sync" })
const canSubmit = computed(() => !preparing.value && (props.modelValue.trim().length > 0 || props.attachments.length > 0))
function label(key, values = {}, fallback = key) {
  let value = props.labels[key] || fallback
  for (const [name, replacement] of Object.entries(values)) value = value.replace(`{${name}}`, () => replacement)
  return value
}
const resize = () => fitToText(textarea.value)
function focus() {
  textarea.value?.focus()
}
function onInput(event) {
  emit("update:modelValue", event.target.value)
  emit("input", event)
}
function onFocus(event) {
  focused.value = true
  emit("focus", event)
}
function onBlur(event) {
  focused.value = false
  emit("blur", event)
}
function onKeydown(event) {
  emit("keydown", event)
  if (event.defaultPrevented || props.disabled) return
  const pinned = props.sendOnEnter
  const isCompact = pinned === null ? props.compactMode : !pinned
  const isTouch = pinned === null ? props.touch : !pinned
  if (shouldSendOnEnter(event, { isCompact, isTouch })) {
    event.preventDefault()
    submit()
  }
}
async function submit() {
  if (props.disabled || !canSubmit.value) return
  const text = props.modelValue
  const attachments = [...props.attachments]
  if (props.managedSubmit) {
    emit("submit", { text, attachments })
    return
  }
  try {
    const parts = await buildMessageParts(text, attachments)
    emit("submit", { text, attachments, parts })
    emit("update:modelValue", "")
    emit("update:attachments", [])
  } catch (error) {
    emit("error", { code: "read-failed", error })
  }
}
function openFile() {
  fileInput.value?.click()
}
function openImage() {
  imageInput.value?.click()
}
function secondaryAction(fn) {
  secondaryOpen.value = false
  fn()
}
function onFileChange(event, kind) {
  addFiles(event.target.files, kind, "file")
  event.target.value = ""
}
function removeAttachment(index) {
  emit("remove", index)
  emit(
    "update:attachments",
    props.attachments.filter((_, itemIndex) => itemIndex !== index),
  )
}
const listens = phoneListens()

/** What was spoken comes after what is there; the user reads it and sends it. */
function writeHeard(text) {
  const before = props.modelValue
  emit("update:modelValue", before && !/\s$/.test(before) ? `${before} ${text}` : before + text)
  nextTick(resize)
}

function onPaste(event) {
  emit("paste", event)
  return takePaste(event)
}
watch(
  () => props.modelValue,
  () => nextTick(resize),
)
defineExpose({ textarea, focus, resize, openFile, openImage, addFiles })
</script>
