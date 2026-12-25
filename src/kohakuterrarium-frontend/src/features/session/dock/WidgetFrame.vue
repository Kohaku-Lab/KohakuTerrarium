<template>
  <section ref="rootEl" tabindex="-1" role="dialog" aria-modal="false" :aria-label="title" class="kt-v2-float kt-v2-edge w-[var(--kt-v2-window,22rem)] max-w-[calc(100vw-2rem)] min-h-28 flex flex-col rounded-xl border shadow-xl overflow-hidden outline-none" :class="keepsHeight ? 'h-[50vh]' : 'max-h-[50vh]'" :data-test="`v2-widget-${id}`" @keydown.esc="onEsc">
    <header class="kt-v2-chrome kt-v2-line h-9 shrink-0 flex items-center gap-2 px-3 border-b kt-text-body font-medium text-warm-700 dark:text-warm-200">
      <span class="truncate">{{ title }}</span>
      <span class="flex-1" />
      <button class="i-carbon-pin text-warm-400 hover:text-warm-700 dark:hover:text-warm-200" :title="t('dock.pin')" :aria-label="t('dock.pin')" data-test="v2-window-pin" @click="ctx.pinWidget(id)" />
      <button class="i-carbon-close text-warm-400 hover:text-warm-700 dark:hover:text-warm-200" :title="t('close')" :aria-label="t('close')" data-test="v2-window-close" @click="ctx.closeWidget()" />
    </header>
    <div class="flex-1 min-h-0 overflow-hidden flex flex-col">
      <component :is="WIDGETS[id]" v-if="WIDGETS[id]" mode="widget" />
      <component :is="extensionPanel" v-else-if="extensionPanel" />
    </div>
  </section>
</template>

<script setup>
import { computed, nextTick, onBeforeUnmount, onMounted, ref } from "vue"

import { dockPanelComponent, dockPanelTitle } from "@/ext/kinds/panels/dockPanels"
import { WIDGETS } from "@/features/session/model/registry"
import { useSessionV2 } from "@/features/session/model/sessionContext"
import { useV2T } from "@/platform/i18n/sessionTexts"
import { enterPage } from "@/platform/keyboard/focus/regions"
import { isShown } from "@/platform/keyboard/focus/stops"

/**
 * The window a dock widget opens in: title, pin, close. It lies over the page, as high as
 * its content and at most half the screen, and stays open while the chat is used; the close
 * button, the dock and Esc close it, and the focus goes back to where it was.
 */
const props = defineProps({ id: { type: String, required: true } })

const ctx = useSessionV2()
const t = useV2T()
const extensionPanel = computed(() => dockPanelComponent(props.id))
const title = computed(() => dockPanelTitle(props.id, () => t(`widget.${props.id}.title`)))
// The search field stays in its place while results come; a panel of an extension may fill the height.
const keepsHeight = computed(() => props.id === "search" || !WIDGETS[props.id])

const rootEl = ref(null)
let before = null
const holdsFocus = () => rootEl.value?.contains(document.activeElement)
onMounted(() => {
  before = document.activeElement
  // Whoever types a message goes on typing.
  if (!holdsFocus() && !before?.closest?.("input, textarea, [contenteditable='true']")) rootEl.value.focus({ preventScroll: true })
})
onBeforeUnmount(() => {
  if (!holdsFocus()) return
  const page = rootEl.value.closest("[data-page]")
  if (before?.isConnected && isShown(before)) before.focus({ preventScroll: true })
  // It was opened from another page.
  else if (page) void nextTick(() => enterPage(page))
})

// An editor inside that takes Esc for itself prevents the default.
function onEsc(event) {
  if (event.defaultPrevented || event.isComposing) return
  event.preventDefault()
  event.stopPropagation()
  ctx.closeWidget()
}
</script>
