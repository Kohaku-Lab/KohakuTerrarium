<template>
  <div ref="hostEl" class="kt-v2-canvas h-full flex min-h-0" data-test="v2-workspace">
    <div v-if="shows.files" class="relative min-w-40 flex min-h-0" :class="roomy ? '' : 'flex-1'" :style="roomy ? { width: `${files.width.value}px` } : null" data-region data-test="v2-ws-files">
      <FileColumn class="kt-v2-panel kt-v2-edge flex-1 min-w-0 border-r" :current="shownChange" @collapse="setFiles(false)" @open-file="onOpenFile" @open-diff="onOpenDiff" @open-change="onOpenChange" />
      <div v-if="roomy" class="kt-v2-grip -right-[5px]" :class="{ 'is-dragging': files.dragging.value }" :title="t('ws.resize')" :aria-label="it('grip.width', { name: t('ws.files') })" :aria-description="it('grip.hint')" data-test="v2-ws-files-grip" v-bind="files.grip.value" />
    </div>
    <button v-else class="kt-v2-panel kt-v2-edge w-8 shrink-0 flex flex-col items-center gap-2 pt-2 border-r text-warm-400 hover:text-warm-700 dark:hover:text-warm-200" :title="t('ws.showFiles')" data-test="v2-files-expand" @click="setFiles(true)">
      <span class="i-carbon-side-panel-open" />
      <span class="i-carbon-folder" />
    </button>

    <EditorColumn v-show="shows.editor" ref="editorEl" class="kt-v2-canvas flex-1 !min-w-72" data-region @ask="setChat(true)" @change-shown="shownChange = $event" />

    <section v-if="shows.chat" class="kt-v2-canvas kt-v2-edge relative min-w-80 min-h-0 flex flex-col border-l" :class="roomy ? '' : 'flex-1'" :style="roomy ? { width: `${chat.width.value}px` } : null" data-region data-test="v2-ws-chat">
      <header class="kt-v2-panel kt-v2-line h-10 shrink-0 flex items-center gap-2 px-3 border-b kt-text-body font-medium text-warm-700 dark:text-warm-200">
        <span class="i-carbon-chat" />
        <span class="flex-1">{{ t("tab.chat") }}</span>
        <TextSizeButton place="chat" class="kt-text-body text-warm-400 hover:text-warm-700 dark:hover:text-warm-200" />
        <button class="i-carbon-side-panel-close kt-text-body text-warm-400 hover:text-warm-700 dark:hover:text-warm-200 rotate-180" :title="t('ws.hideChat')" @click="setChat(false)" />
      </header>
      <div class="flex-1 min-h-0 flex flex-col">
        <ChatColumn narrow />
      </div>
      <div v-if="roomy" class="kt-v2-grip -left-[5px]" :class="{ 'is-dragging': chat.dragging.value }" :title="t('ws.resize')" :aria-label="it('grip.width', { name: t('tab.chat') })" :aria-description="it('grip.hint')" data-test="v2-ws-chat-grip" v-bind="chat.grip.value" />
    </section>
    <button v-else class="kt-v2-panel kt-v2-edge w-8 shrink-0 flex flex-col items-center gap-2 pt-2 border-l text-warm-400 hover:text-warm-700 dark:hover:text-warm-200" :title="t('ws.showChat')" data-test="v2-chat-expand" @click="setChat(true)">
      <span class="i-carbon-side-panel-open rotate-180" />
      <span class="i-carbon-chat" />
    </button>
  </div>
</template>

<script setup>
import { computed, onBeforeUnmount, onMounted, ref, watch } from "vue"

import TextSizeButton from "@/design/textSize/TextSizeButton.vue"
import ChatColumn from "@/features/session/chat/ChatColumn.vue"
import { useEditorStore } from "@/features/editor/editor"
import { useSessionV2 } from "@/features/session/model/sessionContext"
import { useV2T } from "@/platform/i18n/sessionTexts"
import EditorColumn from "@/features/session/workspace/EditorColumn.vue"
import FileColumn from "@/features/session/workspace/FileColumn.vue"
import { useColumnRoom } from "@/features/session/workspace/useColumnRoom"
import { useResizableWidth } from "@/design/split/useResizableWidth"
import { readLocalPref, writeLocalPref } from "@/platform/prefs/uiPrefs"
import { useI18n } from "@/platform/i18n/i18n"

/**
 * The Workspace tab: files | editor | the session's chat. Files and chat
 * collapse per session and resize by their grips (widths shared by every
 * session). Where they do not fit side by side one of them is open and the
 * others are the strips at its sides. A text file named in the chat opens in the editor.
 */
const t = useV2T()
const { t: it } = useI18n()
const session = useSessionV2()
const editor = useEditorStore()
const hostEl = ref(null)
const editorEl = ref(null)
const files = useResizableWidth({ key: "kt.v2.ws.filesWidth", min: 160, max: 520, initial: 256, edge: "right" })
const chat = useResizableWidth({ key: "kt.v2.ws.chatWidth", min: 300, max: 760, initial: 416, edge: "left" })

const key = (part) => `kt.v2.ws.${session.instanceId.value}.${part}`
const filesOpen = ref(readLocalPref(key("files")) !== "0")
const chatOpen = ref(readLocalPref(key("chat")) !== "0")

const roomy = useColumnRoom(hostEl, () => ({ files: filesOpen.value, chat: chatOpen.value }))
// The one open column where there is no room for more; `filesOpen` and `chatOpen` wait for the room.
const only = ref("editor")
const shows = computed(() => (roomy.value ? { files: filesOpen.value, editor: true, chat: chatOpen.value } : { [only.value]: true }))
watch(roomy, (room) => !room && (only.value = editor.activeFilePath ? "editor" : "files"))

function setFiles(open) {
  if (!roomy.value) return void (only.value = open ? "files" : "editor")
  filesOpen.value = open
  writeLocalPref(key("files"), open ? "1" : "0")
}

function setChat(open) {
  if (!roomy.value) return void (only.value = open ? "chat" : "editor")
  chatOpen.value = open
  writeLocalPref(key("chat"), open ? "1" : "0")
}

function onOpenFile(path, node) {
  only.value = "editor"
  editorEl.value?.openFile(path, node)
}

function onOpenDiff(diff) {
  only.value = "editor"
  editorEl.value?.showDiff(diff)
}

// The key of the changed file whose difference the editor shows.
const shownChange = ref("")
function onOpenChange(row, node) {
  only.value = "editor"
  editorEl.value?.showChange({ path: row.path, node, creature: row.creature })
}

async function openHere(payload) {
  const opened = (await editorEl.value?.openNamed(payload)) ?? false
  if (opened) only.value = "editor"
  return opened
}
onMounted(() => (session.openHere.value = openHere))
onBeforeUnmount(() => {
  if (session.openHere.value === openHere) session.openHere.value = null
})
</script>
