<template>
  <div class="h-full flex flex-col bg-white dark:bg-warm-900 overflow-hidden">
    <!-- Tab strip + actions -->
    <div class="flex items-center gap-0.5 px-2 h-8 border-b border-warm-200 dark:border-warm-700 overflow-x-auto shrink-0 text-[11px]">
      <div v-if="canvas.artifacts.length === 0" class="text-warm-400 italic">Nothing here yet</div>
      <button v-for="a in canvas.artifacts" :key="a.id" class="flex items-center gap-1 px-2 py-0.5 rounded transition-colors shrink-0" :class="canvas.activeId === a.id ? 'bg-iolite/15 text-iolite' : 'text-warm-500 hover:text-warm-700 dark:hover:text-warm-300 hover:bg-warm-100 dark:hover:bg-warm-800'" :title="`${a.name} · ${a.type}`" @click="canvas.setActive(a.id)">
        <span :class="typeIcon(a.type)" class="text-[11px]" />
        <span class="truncate max-w-32">{{ a.name }}</span>
        <span class="i-carbon-close text-[10px] opacity-50 hover:opacity-100" title="Remove from canvas" @click.stop="canvas.dismissArtifact(a.id)" />
      </button>

      <div class="flex-1" />

      <!-- Copy + Download buttons (only when an artifact is active) -->
      <template v-if="canvas.activeArtifact && canvas.activeArtifact.type !== 'widget'">
        <button class="w-6 h-6 flex items-center justify-center rounded text-warm-400 hover:text-warm-600 dark:hover:text-warm-300 transition-colors shrink-0" title="Copy to clipboard" @click="copyContent">
          <div class="i-carbon-copy text-[12px]" />
        </button>
        <button class="w-6 h-6 flex items-center justify-center rounded text-warm-400 hover:text-warm-600 dark:hover:text-warm-300 transition-colors shrink-0" title="Download file" @click="downloadContent">
          <div class="i-carbon-download text-[12px]" />
        </button>
      </template>
      <button v-if="canvas.artifacts.length" class="w-6 h-6 flex items-center justify-center rounded text-warm-400 hover:text-warm-600 dark:hover:text-warm-300 transition-colors shrink-0" title="Clear canvas" @click="canvas.clearArtifacts()">
        <div class="i-carbon-close-outline text-[12px]" />
      </button>
    </div>

    <!-- Viewer -->
    <div class="flex-1 min-h-0 overflow-hidden">
      <div v-if="!canvas.activeArtifact" class="h-full flex items-center justify-center text-warm-400 text-xs">
        <div class="text-center">
          <div class="i-carbon-paint-brush text-3xl mb-2 mx-auto opacity-30" />
          <p>{{ t("canvas.empty") }}</p>
          <p class="text-[10px] mt-1 opacity-70">{{ t("canvas.emptyHint", { action: t("chat.openInCanvas") }) }}</p>
        </div>
      </div>

      <CanvasWidgetView v-else-if="viewerType === 'widget'" :store="chat" :canvas="canvas" :event-id="canvas.activeArtifact.content" />
      <InlineUiBlock v-else-if="viewerType === 'ktui'" :key="canvas.activeArtifact.id" :source="canvas.activeArtifact.content" fill @say="(text) => sayToChat(chat, text)" />
      <ImageViewer v-else-if="viewerType === 'image'" :src="picture" :alt="canvas.activeArtifact.name" />
      <CodeViewer v-else-if="viewerType === 'code' || viewerType === 'svg' || viewerType === 'diagram'" :content="canvas.activeArtifact.content" :lang="canvas.activeArtifact.lang" />
      <MarkdownViewer v-else-if="viewerType === 'markdown'" :content="canvas.activeArtifact.content" />
      <AppFrame v-else-if="viewerType === 'html'" :key="canvas.activeArtifact.id" :html="canvas.activeArtifact.content" :title="canvas.activeArtifact.name" fill />
      <CodeViewer v-else :content="canvas.activeArtifact.content" :lang="canvas.activeArtifact.lang" />
    </div>

    <!-- Bottom info strip -->
    <div v-if="canvas.activeArtifact && viewerType !== 'widget' && viewerType !== 'ktui'" class="flex items-center gap-2 px-2 h-6 border-t border-warm-200 dark:border-warm-700 text-[10px] text-warm-500 shrink-0">
      <span class="font-mono">{{ canvas.activeArtifact?.lang || "text" }}</span>
      <template v-if="viewerType !== 'image'">
        <span class="opacity-50">·</span>
        <span>{{ lineCount }} lines</span>
      </template>
    </div>
  </div>
</template>

<script setup>
import { computed } from "vue"

import AppFrame from "@/components/chat/widgets/app/AppFrame.vue"
import CanvasWidgetView from "@/components/chat/widgets/CanvasWidgetView.vue"
import InlineUiBlock from "@/components/chat/widgets/ktui/InlineUiBlock.vue"
import { sayToChat } from "@/components/chat/widgets/ktui/sayMessage.js"
import CodeViewer from "@/components/panels/canvas/CodeViewer.vue"
import ImageViewer from "@/components/panels/canvas/ImageViewer.vue"
import MarkdownViewer from "@/components/panels/canvas/MarkdownViewer.vue"
import { creatureNameFor } from "@/components/session-v2/model/creatureKeys"
import { inConversation } from "@/public/chat/mediaRefs"
import { useCanvasStore } from "@/stores/canvas"
import { useChatStore } from "@/stores/chat"
import { useSharedT } from "@/utils/i18n/sharedT"

const t = useSharedT()

const canvas = useCanvasStore()
const chat = useChatStore()

const picture = computed(() => inConversation(canvas.activeArtifact?.content || "", { session: chat._instanceGraphId || chat._instanceId, creature: creatureNameFor(canvas.activeArtifact?.tab || chat.activeTab, chat._rootSourceName) }))
const viewerType = computed(() => canvas.activeArtifact?.type || "code")
const lineCount = computed(() => {
  const c = canvas.activeArtifact?.content
  return c ? c.split("\n").length : 0
})

function typeIcon(t) {
  return (
    {
      code: "i-carbon-code",
      markdown: "i-carbon-document",
      html: "i-carbon-html",
      svg: "i-carbon-image",
      image: "i-carbon-image",
      diagram: "i-carbon-flow-connection",
      table: "i-carbon-data-table",
      widget: "i-carbon-application-web",
    }[t] || "i-carbon-document"
  )
}

function copyContent() {
  const art = canvas.activeArtifact
  if (!art?.content) return
  // Images: write a Blob to the clipboard when the browser supports it,
  // otherwise fall back to copying the URL as text. ``data:`` URLs
  // round-trip cleanly through fetch().
  if (art.type === "image") {
    if (navigator.clipboard?.write && typeof window.ClipboardItem === "function") {
      fetch(picture.value)
        .then((r) => r.blob())
        .then((blob) => {
          const item = new ClipboardItem({ [blob.type || "image/png"]: blob })
          return navigator.clipboard.write([item])
        })
        .catch(() => {
          // Fall back to copying the URL itself.
          navigator.clipboard?.writeText(art.content).catch(() => {})
        })
      return
    }
    navigator.clipboard?.writeText(art.content).catch(() => {})
    return
  }
  navigator.clipboard?.writeText(art.content).catch(() => {})
}

function downloadContent() {
  const art = canvas.activeArtifact
  if (!art?.content) return
  const ext =
    {
      code: art.lang || "txt",
      markdown: "md",
      html: "html",
      svg: "svg",
      image: art.lang || "png",
      diagram: "mmd",
      table: "csv",
    }[art.type] || "txt"
  const name = (art.name || "artifact").replace(/[^a-zA-Z0-9_.-]/g, "_") + "." + ext
  if (art.type === "image") {
    // Image content is a URL (data: or remote). Anchor download keeps
    // bytes intact for both cases.
    const a = document.createElement("a")
    a.href = picture.value
    a.download = name
    a.click()
    return
  }
  const blob = new Blob([art.content], { type: "text/plain" })
  const url = URL.createObjectURL(blob)
  const a = document.createElement("a")
  a.href = url
  a.download = name
  a.click()
  URL.revokeObjectURL(url)
}
</script>
