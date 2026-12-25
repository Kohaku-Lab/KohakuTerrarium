<template>
  <!--
    WidgetBlock: the chrome around one widget. Looks the renderer up in the
    widget registry, adds the local minimize toggle, catches renderer errors
    (shows the fallback text and the error), and shows the fallback when no
    renderer is registered. ``mode="chat"`` honours the widget surface: a
    canvas or side-panel widget leaves a stub in the chat, a modal widget
    opens a dialog. ``mode="inline"`` always draws the body in place. A
    widget its renderer marks ``hidden`` draws nothing at all, one it marks
    ``bare`` only its body.
  -->
  <div v-if="placement === 'stub'" class="widget-stub" data-test="widget-stub">
    <span :class="icon" class="kt-text-body" />
    <span class="kt-text-body font-medium truncate">{{ summary || widget.renderer }}</span>
    <span class="kt-text-micro text-warm-400">{{ stubLabel }}</span>
    <el-button v-if="canReveal" size="small" link type="primary" data-test="widget-stub-open" @click="reveal">{{ t("chat.widget.open") }}</el-button>
  </div>
  <div v-else-if="placement !== 'hidden'" class="ui-event-wrapper" :class="{ 'ui-event-collapsed-wrapper': collapsed, 'widget-closed': widget.closed && !isLegacy && !bare, 'widget-fill': fill }" :role="bare || collapsed ? null : 'group'" :aria-label="bare || collapsed ? null : summary || widget.title || null" :data-widget="widget.renderer">
    <button v-if="canMoveToCanvas" class="widget-to-canvas" :title="t('chat.openInCanvas')" data-test="widget-open-in-canvas" @click="host.openInCanvas()">
      <span class="i-carbon-launch" />
    </button>
    <button v-if="collapsed && folded" type="button" class="widget-folded" :title="t('chat.widget.expand')" aria-expanded="false" data-test="widget-folded" @click="collapsed = false">
      <span class="shrink-0" :class="folded.icon" />
      <span class="shrink-0 font-mono font-semibold">{{ folded.name }}</span>
      <span class="flex-1 min-w-0 truncate font-mono">{{ folded.text }}</span>
      <span class="shrink-0 max-w-[50%] truncate">{{ folded.ending }}</span>
      <span class="i-carbon-chevron-down shrink-0 kt-text-micro" />
    </button>
    <button v-else-if="!bare" class="ui-event-minimize" :title="t(collapsed ? 'chat.widget.expand' : 'chat.widget.minimize')" :aria-expanded="!collapsed" @click="collapsed = !collapsed">
      <span :class="collapsed ? 'i-carbon-add' : 'i-carbon-subtract'" />
    </button>
    <div v-if="collapsed && !folded" class="ui-event-collapsed-summary">
      <span :class="icon" class="kt-text-caption" />
      <span class="kt-text-caption">{{ summary }}</span>
      <span v-if="pending" class="kt-text-micro text-amber ml-2">{{ t("chat.widget.pending") }}</span>
    </div>
    <div v-show="!collapsed" class="ui-event-body">
      <div v-if="renderError" class="widget-notice widget-error" data-test="widget-error">
        <div v-if="widget.fallback" class="kt-text-body whitespace-pre-wrap">{{ widget.fallback }}</div>
        <div class="kt-text-caption text-coral">{{ t("chat.widget.renderFailed", { error: renderError }) }}</div>
      </div>
      <div v-else-if="!entry" class="widget-notice" data-test="widget-unsupported">
        <div class="kt-text-body whitespace-pre-wrap">{{ widget.fallback || t("chat.widget.unsupported", { name: widget.renderer }) }}</div>
      </div>
      <el-dialog v-else-if="placement === 'modal'" v-model="dialogOpen" :title="widget.title || summary" width="min(640px, 92vw)" append-to-body data-test="widget-modal">
        <component :is="entry.component" :widget="widget" :host="host" />
      </el-dialog>
      <component :is="entry.component" v-else :widget="widget" :host="host" />
      <div v-if="placement === 'modal' && !dialogOpen && entry && !renderError" class="widget-stub">
        <span class="kt-text-caption">{{ widget.title || summary }}</span>
        <el-button size="small" link type="primary" data-test="widget-modal-open" @click="dialogOpen = true">{{ t("chat.widget.open") }}</el-button>
      </div>
      <div v-if="widget.closed && !isLegacy && !bare" class="kt-text-micro text-warm-400 px-1" data-test="widget-closed">{{ t("chat.widget.closed") }}</div>
    </div>
  </div>
</template>

<script setup>
import { computed, onErrorCaptured, ref, watch } from "vue"
import { ElButton, ElDialog } from "element-plus"

import { effectiveSurface, findWidgetRenderer, widgetBare, widgetHidden } from "@/ext/kinds/chat/widgets.js"
import { ensureBuiltinWidgetRenderers } from "./builtin.js"
import "./builtinViews.js"
import { provideWidget, useWidgetSurfaceOpener } from "./useWidget.js"
import { legacyKindOf } from "@/state/message/widgetModel.js"
import { useSharedT } from "@/platform/i18n/sharedT"

const t = useSharedT()

ensureBuiltinWidgetRenderers()

const props = defineProps({
  widget: { type: Object, required: true },
  host: { type: Object, required: true },
  mode: { type: String, default: "chat" },
})

const renderError = ref("")
const dialogOpen = ref(!props.widget.closed)
const opener = useWidgetSurfaceOpener()

const entry = computed(() => findWidgetRenderer(props.widget.renderer))
const isLegacy = computed(() => legacyKindOf(props.widget.renderer) !== null)
const surface = computed(() => effectiveSurface(props.widget.renderer, props.widget.surface))

const placement = computed(() => {
  if (widgetHidden(props.widget)) return "hidden"
  if (props.mode === "inline" || !entry.value) return "inline"
  if (surface.value === "canvas" || surface.value === "side-panel") return "stub"
  if (surface.value === "modal") return "modal"
  return "inline"
})

const bare = computed(() => widgetBare(props.widget))
const fill = computed(() => props.mode === "inline" && surface.value === "canvas")
const icon = computed(() => entry.value?.icon?.(props.widget) || "i-carbon-application text-warm-500")
const summary = computed(() => entry.value?.summary?.(props.widget, t) || props.widget.title || "")
const folded = computed(() => entry.value?.folded?.(props.widget, t) || null)
const collapsed = ref(!!folded.value)
const pending = computed(() => props.widget.awaiting === true && !props.widget.closed)
const stubLabel = computed(() => t(surface.value === "canvas" ? "chat.widget.inCanvas" : "chat.widget.inSidePanel"))
const canMoveToCanvas = computed(() => props.mode === "chat" && placement.value === "inline" && !bare.value && !isLegacy.value && !props.widget.closed && (entry.value?.surfaces || []).includes("canvas") && typeof props.host?.openInCanvas === "function")
const canReveal = computed(() => typeof opener?.open === "function" && (opener.surfaces || []).includes(surface.value))

watch(
  () => props.widget.closed,
  (closed) => {
    if (closed) dialogOpen.value = false
  },
)
watch(
  () => !!folded.value,
  (folds) => (collapsed.value = folds),
)
watch(
  () => props.widget.renderer,
  () => (renderError.value = ""),
)

provideWidget({
  get widget() {
    return props.widget
  },
  get host() {
    return props.host
  },
})

onErrorCaptured((err) => {
  renderError.value = err?.message || String(err)
  return false
})

function reveal() {
  opener?.open?.(surface.value, props.widget.id)
}
</script>

<style scoped>
.ui-event-wrapper {
  position: relative;
}
.widget-fill {
  display: flex;
  flex-direction: column;
  height: 100%;
}
.widget-fill > .ui-event-body {
  flex: 1;
  min-height: 0;
}
.ui-event-collapsed-wrapper {
  margin: 0.25rem 0;
}
.ui-event-minimize {
  position: absolute;
  top: 0.5rem;
  right: 0.5rem;
  width: 1.25rem;
  height: 1.25rem;
  display: flex;
  align-items: center;
  justify-content: center;
  border-radius: 0.25rem;
  color: var(--color-text-muted, rgba(160, 160, 160, 0.7));
  background: transparent;
  border: 0;
  cursor: pointer;
  font-size: var(--kt-fs-caption);
  z-index: 1;
  transition:
    background 0.15s,
    color 0.15s;
}
/* On the line of the card's title. */
.ui-event-wrapper:not(.ui-event-collapsed-wrapper) > :is(.ui-event-minimize, .widget-to-canvas) {
  top: 0.6875rem;
}
.widget-to-canvas {
  position: absolute;
  top: 0.5rem;
  right: 2rem;
  width: 1.25rem;
  height: 1.25rem;
  display: flex;
  align-items: center;
  justify-content: center;
  border-radius: 0.25rem;
  color: var(--color-text-muted, rgba(160, 160, 160, 0.7));
  background: transparent;
  border: 0;
  cursor: pointer;
  font-size: var(--kt-fs-caption);
  z-index: 1;
}
@media (pointer: coarse) {
  .widget-to-canvas::after,
  .ui-event-minimize::after {
    content: "";
    position: absolute;
    inset: -0.75rem;
  }
  .widget-to-canvas {
    right: 3.25rem;
  }
}
.widget-to-canvas:hover,
.ui-event-minimize:hover {
  background: var(--color-card-hover, rgba(160, 160, 160, 0.12));
  color: var(--color-text, inherit);
}
.ui-event-collapsed-summary {
  display: flex;
  align-items: center;
  gap: 0.375rem;
  padding: 0.375rem 0.625rem;
  border: 1px dashed var(--color-border, rgba(160, 160, 160, 0.2));
  border-radius: 0.375rem;
  color: var(--color-text-muted, rgba(160, 160, 160, 0.85));
  background: var(--color-card, rgba(160, 160, 160, 0.03));
}
.widget-folded {
  display: flex;
  align-items: center;
  gap: 0.5rem;
  width: 100%;
  min-height: 2rem;
  padding: 0.25rem 0.75rem;
  border: 1px solid var(--color-border);
  border-radius: 0.5rem;
  color: var(--kg-muted);
  background: transparent;
  font-size: var(--kt-fs-caption);
  text-align: left;
  cursor: pointer;
}
.widget-folded:hover {
  background: var(--color-card-hover, rgba(160, 160, 160, 0.12));
}
.widget-closed .ui-event-body {
  opacity: 0.75;
}
.widget-notice {
  border: 1px solid var(--color-border, rgba(160, 160, 160, 0.18));
  border-radius: 0.5rem;
  padding: 0.625rem 0.75rem;
  margin: 0.5rem 0;
}
.widget-stub {
  display: flex;
  align-items: center;
  gap: 0.5rem;
  padding: 0.375rem 0.625rem;
  margin: 0.25rem 0;
  border: 1px solid var(--color-border, rgba(160, 160, 160, 0.2));
  border-radius: 0.375rem;
}
</style>
