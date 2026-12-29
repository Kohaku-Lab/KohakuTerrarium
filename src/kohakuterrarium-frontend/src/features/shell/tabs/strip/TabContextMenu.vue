<template>
  <div ref="backdropEl" class="kt-tap fixed inset-0 z-[60]" @click.stop="$emit('close')" @contextmenu.prevent.stop="$emit('close')">
    <div ref="menuEl" role="menu" :aria-label="name" class="absolute box-border max-w-[calc(100%-8px)] max-h-[calc(100%-8px)] overflow-auto w-52 bg-warm-50 dark:bg-warm-900 border border-solid border-warm-200 dark:border-warm-700 rounded shadow-lg py-1 kt-text-body" @click.stop @contextmenu.prevent.stop>
      <div class="px-3 py-1 text-warm-400 truncate kt-text-micro border-b border-warm-200 dark:border-warm-700 mb-1">
        {{ name }}
      </div>

      <button role="menuitem" class="w-full text-left px-3 py-1.5 flex items-center gap-2 hover:bg-warm-200/60 dark:hover:bg-warm-800" @click="emitAndClose('refresh')"><span class="i-carbon-renew text-iolite" /> {{ t("shell.tab.refresh") }}</button>

      <button v-if="canPopOut" role="menuitem" class="w-full text-left px-3 py-1.5 flex items-center gap-2 hover:bg-warm-200/60 dark:hover:bg-warm-800" data-test="tab-move-to-window" @click="moveToWindow"><span class="i-carbon-launch text-iolite" /> {{ t("shell.tab.moveToWindow") }}</button>

      <div class="my-1 border-t border-warm-200 dark:border-warm-700" />

      <button role="menuitem" class="w-full text-left px-3 py-1.5 flex items-center gap-2" :class="isDashboard ? 'opacity-40 cursor-not-allowed' : 'hover:bg-warm-200/60 dark:hover:bg-warm-800'" :title="isDashboard ? t('shell.tab.dashboardLocked') : ''" :disabled="isDashboard" @click="!isDashboard && emitAndClose('closeTab')"><span class="i-carbon-close" /> {{ t("shell.tab.close") }}</button>
      <button role="menuitem" class="w-full text-left px-3 py-1.5 flex items-center gap-2" :class="hasLeft ? 'hover:bg-warm-200/60 dark:hover:bg-warm-800' : 'opacity-40 cursor-not-allowed'" :disabled="!hasLeft" @click="hasLeft && emitAndClose('closeLeft')"><span class="i-carbon-arrow-left" /> {{ t("shell.tab.closeLeft") }}</button>
      <button role="menuitem" class="w-full text-left px-3 py-1.5 flex items-center gap-2" :class="hasRight ? 'hover:bg-warm-200/60 dark:hover:bg-warm-800' : 'opacity-40 cursor-not-allowed'" :disabled="!hasRight" @click="hasRight && emitAndClose('closeRight')"><span class="i-carbon-arrow-right" /> {{ t("shell.tab.closeRight") }}</button>
      <button role="menuitem" class="w-full text-left px-3 py-1.5 flex items-center gap-2" :class="hasOthers ? 'hover:bg-warm-200/60 dark:hover:bg-warm-800' : 'opacity-40 cursor-not-allowed'" :disabled="!hasOthers" @click="hasOthers && emitAndClose('closeOthers')"><span class="i-carbon-close-large" /> {{ t("shell.tab.closeOthers") }}</button>
      <button role="menuitem" class="w-full text-left px-3 py-1.5 flex items-center gap-2 hover:bg-warm-200/60 dark:hover:bg-warm-800" @click="emitAndClose('closeAll')"><span class="i-carbon-erase" /> {{ t("shell.tab.closeAll") }}</button>

      <template v-if="hasActions">
        <div class="my-1 border-t border-warm-200 dark:border-warm-700" />
        <ActionButtons target="tab" variant="menu" :context="actionContext" @ran="emit('close')" />
      </template>
    </div>
  </div>
</template>

<script setup>
import { computed, ref } from "vue"

import { moveTabToWindow } from "@/features/shell/popout/useDesktopPopout"
import { useFloatingMenu } from "@/design/menu/useFloatingMenu"
import ActionButtons from "@/ext/kinds/actions/ActionButtons.vue"
import { actionsFor } from "@/ext/kinds/actions/actions"
import { popoutWindowsSupported } from "@/platform/desktop/hostBridge"
import { useI18n } from "@/platform/i18n/i18n"

const { t } = useI18n()

const props = defineProps({
  tab: { type: Object, required: true },
  name: { type: String, default: "" },
  position: { type: Object, default: () => ({ x: 0, y: 0 }) },
  /** Index of ``tab`` within ``useTabsStore().tabs`` — drives the
   *  left/right enable/disable. Computed by the parent. */
  index: { type: Number, default: -1 },
  /** Total tab count (so ``Close right`` knows when nothing's to do). */
  total: { type: Number, default: 0 },
})
const emit = defineEmits(["close", "refresh", "closeTab", "closeLeft", "closeRight", "closeOthers", "closeAll"])

const backdropEl = ref(null)
const menuEl = ref(null)
useFloatingMenu({ backdropEl, menuEl, anchor: () => props.position, onClose: () => emit("close") })

const hasActions = computed(() => actionsFor("tab").length > 0)
const actionContext = () => ({ id: props.tab.id, kind: props.tab.kind || "", label: props.tab.label || "" })
const isDashboard = computed(() => props.tab.id === "dashboard")
const hasLeft = computed(() => props.index > 0)
const hasRight = computed(() => props.index >= 0 && props.index < props.total - 1)
const hasOthers = computed(() => props.total > 1)

const canPopOut = computed(() => props.tab.kind === "attach" && popoutWindowsSupported())

function moveToWindow() {
  void moveTabToWindow(props.tab)
  emit("close")
}

function emitAndClose(name) {
  emit(name)
  emit("close")
}
</script>
