<template>
  <CanvasWidgetView v-if="viewer === 'widget'" :store="ctx.chat" :canvas="canvas" :event-id="artifact.content" />
  <InlineUiBlock v-else-if="viewer === 'ktui' && !source" :source="artifact.content" fill @say="(text) => sayToChat(ctx.chat, text)" />
  <div v-else class="h-full min-h-0 overflow-auto" :class="viewer === 'image' ? 'flex items-center justify-center bg-warm-100 dark:bg-warm-950 p-4' : ''">
    <img v-if="viewer === 'image'" :src="picture" :alt="artifact.name" class="max-w-full max-h-full object-contain rounded shadow-sm" />
    <AppFrame v-else-if="viewer === 'html' && !source" ref="frame" :html="artifact.content" :title="artifact.name" :bar="false" bridge fill />
    <div v-else-if="viewer === 'markdown' && !source" class="px-5 py-4 kt-text-emphasis text-warm-800 dark:text-warm-200" :style="textZoom('canvas')"><MarkdownRenderer :content="artifact.content" /></div>
    <div v-else class="px-3 py-2 kt-text-caption" :style="textZoom('canvas')"><MarkdownRenderer :content="fenced" /></div>
  </div>
</template>

<script setup>
import { computed, ref } from "vue"

import MarkdownRenderer from "@/features/chat/markdown/MarkdownRenderer.vue"
import AppFrame from "@/features/chat/widgets/app/AppFrame.vue"
import CanvasWidgetView from "@/features/chat/widgets/CanvasWidgetView.vue"
import InlineUiBlock from "@/features/chat/widgets/ktui/InlineUiBlock.vue"
import { sayToChat } from "@/features/chat/widgets/ktui/sayMessage.js"
import { findWidgetMessage } from "@/features/chat/widgets/widgetHost.js"
import { canvasPicture, provideConversationFiles } from "@/features/session/model/files/conversationFiles"
import { useSessionV2 } from "@/features/session/model/sessionContext"
import { artifactViewer } from "@/features/session/model/widgets/widgetData"
import { useCanvasStore } from "@/features/canvas/store/canvas"
import { textZoom } from "@/platform/textSize/sizes"

/** One canvas artifact at full size: image, widget, a pinned HTML block as a sandboxed app, rendered markdown, or highlighted code. */
const props = defineProps({
  artifact: { type: Object, required: true },
  source: { type: Boolean, default: false },
})

const ctx = useSessionV2()
const frame = ref(null)
const canvas = useCanvasStore(ctx.instanceId.value)
const madeIn = computed(() => (props.artifact.type === "widget" ? findWidgetMessage(ctx.chat, props.artifact.content)?.tab : props.artifact.tab))
provideConversationFiles(ctx, () => madeIn.value || ctx.chat.activeTab, { inSide: true })
const viewer = computed(() => artifactViewer(props.artifact))
const picture = computed(() => canvasPicture(ctx, props.artifact))
// Code goes through the chat markdown renderer as one fenced block, for its highlighting.
const fenced = computed(() => {
  const body = String(props.artifact.content || "")
  const fence = body.includes("```") ? "~~~~" : "```"
  const lang = viewer.value === "code" ? props.artifact.lang || "" : props.artifact.type === "html" ? "html" : "markdown"
  return `${fence}${lang}\n${body}\n${fence}`
})

defineExpose({
  reload: () => frame.value?.reload(),
  openInTab: () => frame.value?.openInTab(),
  fullscreen: () => frame.value?.enterFullscreen(),
})
</script>
