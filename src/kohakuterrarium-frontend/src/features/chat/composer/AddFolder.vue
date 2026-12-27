<template>
  <FolderButton v-model:open="open" class="kt-chat-composer__action--attach" :title="t('touch.attach.title')" :groups="[{ id: 'add', items }]" :disabled="disabled" test-id="attach-folder"><span class="i-carbon-add" /></FolderButton>
  <input v-for="row in rows" :key="row.id" :ref="(el) => (inputs[row.id] = el)" type="file" class="hidden" :accept="row.image ? 'image/*' : undefined" :capture="row.id === 'camera' ? 'environment' : undefined" :multiple="row.id !== 'camera'" :data-test="`attach-input-${row.id}`" @change="onChange($event, row.image ? 'image' : 'file')" />
</template>

<script setup>
import { computed, ref } from "vue"

import FolderButton from "@/design/folder/FolderButton.vue"
import { attachRows } from "@/features/chat/composer/attachRows"
import { useShellKind } from "@/platform/device/useShellKind"
import { useI18n } from "@/platform/i18n/i18n"

/** The plus of a phone's message box, a folder of what can be put into a message: files, as `files` with their kind, and `more` of the page's own, each `{ id, icon, name, run }`. */
const props = defineProps({
  more: { type: Array, default: () => [] },
  disabled: { type: Boolean, default: false },
})
const emit = defineEmits(["files"])

const { t } = useI18n()
const { byFinger } = useShellKind()
const open = ref(false)
const rows = computed(() => attachRows(byFinger.value))
const inputs = {}
const items = computed(() => [...rows.value.map((row) => ({ id: `attach-${row.id}`, icon: row.icon, name: t(`touch.attach.${row.id}`), run: () => inputs[row.id]?.click() })), ...props.more.map((one) => ({ ...one, id: `attach-${one.id}` }))])

function onChange(event, kind) {
  const files = [...event.target.files]
  event.target.value = ""
  if (files.length) emit("files", files, kind)
}
</script>
