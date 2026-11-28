<template>
  <div ref="backdropEl" class="fixed inset-0 z-[60]" @click.stop="emit('close')" @contextmenu.prevent.stop="emit('close')">
    <div ref="menuEl" class="rail-menu absolute w-48 bg-warm-50 dark:bg-warm-900 border border-warm-200 dark:border-warm-700 rounded shadow-lg py-1 text-xs" :style="menuStyle" @click.stop @contextmenu.prevent.stop>
      <div class="px-3 py-1 text-warm-400 truncate text-[10px] uppercase tracking-wider border-b border-warm-200 dark:border-warm-700 mb-1">
        {{ instance.config_name }}
      </div>
      <button class="w-full text-left px-3 py-1.5 hover:bg-warm-100 dark:hover:bg-warm-800 flex items-center gap-2" @click="emitAndClose('toggle-chat')">
        <span class="i-carbon-chat" />
        {{ chatOpen ? t("shell.rail.closeChat") : t("shell.rail.openChat") }}
      </button>
      <button class="w-full text-left px-3 py-1.5 hover:bg-warm-100 dark:hover:bg-warm-800 flex items-center gap-2" @click="emitAndClose('toggle-inspector')">
        <span class="i-carbon-radar" />
        {{ inspectorOpen ? t("shell.rail.closeInspector") : t("shell.rail.openInspector") }}
      </button>
      <button v-if="canPopOut" class="w-full text-left px-3 py-1.5 hover:bg-warm-100 dark:hover:bg-warm-800 flex items-center gap-2" data-test="rail-open-in-window" @click="openInWindow">
        <span class="i-carbon-launch" />
        {{ t("shell.rail.openInWindow") }}
      </button>
      <div class="border-t border-warm-200 dark:border-warm-700 my-1" />
      <button class="w-full text-left px-3 py-1.5 hover:bg-warm-100 dark:hover:bg-warm-800 flex items-center gap-2" :disabled="!chatOpen && !inspectorOpen" :class="{ 'opacity-50 cursor-not-allowed': !chatOpen && !inspectorOpen }" @click="emitAndClose('detach')">
        <span class="i-carbon-disconnect" />
        {{ t("shell.rail.detachAll") }}
      </button>
      <button class="w-full text-left px-3 py-1.5 hover:bg-warm-100 dark:hover:bg-warm-800 flex items-center gap-2 text-coral" @click="emitAndClose('end')">
        <span class="i-carbon-stop-filled" />
        {{ t("shell.rail.endConversation") }}
      </button>
      <template v-if="hasActions">
        <div class="border-t border-warm-200 dark:border-warm-700 my-1" />
        <ActionButtons target="rail-item" variant="menu" :context="actionContext" @ran="emit('close')" />
      </template>
    </div>
  </div>
</template>

<script setup>
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from "vue"

import { popOutInstance } from "@/composables/useDesktopPopout"
import ActionButtons from "@/ext/ActionButtons.vue"
import { actionsFor } from "@/ext/actions"
import { popoutWindowsSupported } from "@/utils/hostBridge"
import { useI18n } from "@/utils/i18n"

const props = defineProps({
  instance: { type: Object, required: true },
  position: { type: Object, default: () => ({ x: 0, y: 0 }) },
  chatOpen: { type: Boolean, default: false },
  inspectorOpen: { type: Boolean, default: false },
})
const emit = defineEmits(["close", "toggle-chat", "toggle-inspector", "detach", "end"])
const { t } = useI18n()

const hasActions = computed(() => actionsFor("rail-item").length > 0)
const actionContext = () => ({ id: props.instance.id ?? "", name: props.instance.config_name || "" })

const canPopOut = computed(() => popoutWindowsSupported())

const gap = 4
const backdropEl = ref(null)
const menuEl = ref(null)
const menuStyle = ref(measurePosition())
let observer

function measurePosition() {
  const backdrop = backdropEl.value
  const menu = menuEl.value
  const bounds = backdrop?.getBoundingClientRect()
  const zoom = Number.parseFloat(document.documentElement.style.zoom)
  const cssZoom = Number.isFinite(zoom) && zoom > 0 ? zoom : 1
  const scaleX = backdrop?.offsetWidth && bounds.width > 0 ? bounds.width / backdrop.offsetWidth : cssZoom
  const scaleY = backdrop?.offsetHeight && bounds.height > 0 ? bounds.height / backdrop.offsetHeight : scaleX
  const x = (props.position.x - (bounds?.left ?? 0)) / scaleX
  const y = (props.position.y - (bounds?.top ?? 0)) / scaleY
  const viewportW = backdrop?.clientWidth || window.innerWidth / scaleX
  const viewportH = backdrop?.clientHeight || window.innerHeight / scaleY
  const menuW = menu?.offsetWidth || (menu?.getBoundingClientRect().width ?? 0) / scaleX
  const menuH = menu?.offsetHeight || (menu?.getBoundingClientRect().height ?? 0) / scaleY
  const left = Math.max(gap, Math.min(x, viewportW - menuW - gap))
  const top = Math.max(gap, Math.min(y + menuH > viewportH - gap ? y - menuH : y, viewportH - menuH - gap))
  return { left: `${left}px`, top: `${top}px` }
}

function updatePosition() {
  menuStyle.value = measurePosition()
}

function onKeydown(event) {
  if (event.key === "Escape") {
    event.preventDefault()
    event.stopPropagation()
    emit("close")
  }
}

watch(() => [props.position.x, props.position.y], updatePosition, { flush: "post" })
onMounted(() => {
  nextTick(updatePosition)
  window.addEventListener("resize", updatePosition)
  window.addEventListener("keydown", onKeydown, true)
  if (typeof ResizeObserver !== "undefined") {
    observer = new ResizeObserver(updatePosition)
    if (menuEl.value) observer.observe(menuEl.value, { box: "border-box" })
    if (backdropEl.value) observer.observe(backdropEl.value)
  }
})
onBeforeUnmount(() => {
  observer?.disconnect()
  window.removeEventListener("resize", updatePosition)
  window.removeEventListener("keydown", onKeydown, true)
})

function openInWindow() {
  void popOutInstance(props.instance)
  emit("close")
}

function emitAndClose(name) {
  emit(name)
  emit("close")
}
</script>

<style scoped>
.rail-menu {
  box-sizing: border-box;
  max-width: calc(100% - 8px);
  max-height: calc(100% - 8px);
  overflow: auto;
}
</style>
