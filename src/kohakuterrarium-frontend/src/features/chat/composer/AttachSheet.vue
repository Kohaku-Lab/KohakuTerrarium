<template>
  <AppSheet :depth="depth" :title="t('touch.attach.title')" test-id="attach-sheet" @close="$emit('close')" @back="$emit('back')">
    <button v-for="row in rows" :key="row.id" type="button" :class="ROW" :data-test="`attach-${row.id}`" @click="inputs[row.id]?.click()"><span :class="row.icon" class="text-lg text-warm-500 shrink-0" />{{ t(`touch.attach.${row.id}`) }}</button>
    <button v-if="project" type="button" :class="ROW" data-test="attach-project" @click="$emit('project')"><span class="i-carbon-folder text-lg text-warm-500 shrink-0" />{{ t("touch.attach.project") }}</button>
    <button v-if="commands" type="button" :class="ROW" data-test="attach-command" @click="$emit('command')"><span class="i-carbon-terminal text-lg text-warm-500 shrink-0" />{{ t("touch.attach.command") }}</button>
    <button v-if="stickers" type="button" :class="ROW" data-test="attach-stickers" @click="$emit('stickers')"><span class="i-carbon-face-satisfied text-lg text-warm-500 shrink-0" />{{ t("stickers.title") }}</button>
    <input v-for="row in rows" :key="`input:${row.id}`" :ref="(el) => (inputs[row.id] = el)" type="file" class="hidden" :accept="row.image ? 'image/*' : undefined" :capture="row.id === 'camera' ? 'environment' : undefined" :multiple="row.id !== 'camera'" :data-test="`attach-input-${row.id}`" @change="onChange($event, row.image ? 'image' : 'file')" />
  </AppSheet>
</template>

<script setup>
import { computed } from "vue"

import AppSheet from "@/design/sheet/AppSheet.vue"
import { useShellKind } from "@/platform/device/useShellKind"
import { useI18n } from "@/platform/i18n/i18n"

/**
 * What can be put into a message on a phone: a new photo where a finger is used, pictures or files,
 * with `project` the path of a file where the creature works, and with
 * `commands` a slash command, with `stickers` a sticker. `files` gives the chosen files and their kind.
 */
defineProps({
  commands: { type: Boolean, default: false },
  project: { type: Boolean, default: false },
  stickers: { type: Boolean, default: false },
  depth: { type: Number, default: 1 },
})
const emit = defineEmits(["files", "project", "command", "stickers", "close", "back"])

const ROW = "kt-v2-line w-full min-h-14 flex items-center gap-3 px-4 py-2 border-x-0 border-t-0 border-b text-left text-[15.5px] text-warm-800 dark:text-warm-100 active:bg-warm-200/60 dark:active:bg-warm-800"
const ROWS = [
  { id: "camera", icon: "i-carbon-camera", image: true },
  { id: "image", icon: "i-carbon-image", image: true },
  { id: "file", icon: "i-carbon-document", image: false },
]

const { t } = useI18n()
const { byFinger } = useShellKind()
const rows = computed(() => ROWS.filter((row) => row.id !== "camera" || byFinger.value))
const inputs = {}

function onChange(event, kind) {
  const files = [...event.target.files]
  event.target.value = ""
  if (files.length) emit("files", files, kind)
}
</script>
