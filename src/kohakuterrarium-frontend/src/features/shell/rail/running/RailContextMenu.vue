<template>
  <div ref="backdropEl" class="kt-tap fixed inset-0 z-[60]" :style="above" @click.stop="emit('close')" @contextmenu.prevent.stop="emit('close')">
    <div ref="menuEl" role="menu" :aria-label="name" class="rail-menu absolute w-48 bg-warm-50 dark:bg-warm-900 border border-solid border-warm-200 dark:border-warm-700 rounded shadow-lg py-1 kt-text-body" @click.stop @contextmenu.prevent.stop>
      <div class="px-3 py-1 text-warm-400 truncate kt-text-micro border-b border-warm-200 dark:border-warm-700 mb-1">
        {{ name }}
      </div>
      <button role="menuitem" class="w-full text-left px-3 py-1.5 hover:bg-warm-200/60 dark:hover:bg-warm-800 flex items-center gap-2" @click="emitAndClose('toggle-chat')">
        <span class="i-carbon-chat" />
        {{ chatOpen ? t("shell.rail.closeChat") : t("shell.rail.openChat") }}
      </button>
      <button role="menuitem" class="w-full text-left px-3 py-1.5 hover:bg-warm-200/60 dark:hover:bg-warm-800 flex items-center gap-2" @click="emitAndClose('toggle-inspector')">
        <span class="i-carbon-radar" />
        {{ inspectorOpen ? t("shell.rail.closeInspector") : t("shell.rail.openInspector") }}
      </button>
      <button v-if="canPopOut" role="menuitem" class="w-full text-left px-3 py-1.5 hover:bg-warm-200/60 dark:hover:bg-warm-800 flex items-center gap-2" data-test="rail-open-in-window" @click="openInWindow">
        <span class="i-carbon-launch" />
        {{ t("shell.rail.openInWindow") }}
      </button>
      <template v-if="marks">
        <div class="border-t border-warm-200 dark:border-warm-700 my-1" />
        <button v-for="one in markEntries(marks)" :key="one.id" role="menuitem" class="w-full text-left px-3 py-1.5 hover:bg-warm-200/60 dark:hover:bg-warm-800 flex items-center gap-2" :data-test="`rail-${one.id}`" @click="mark(one.id)"><span :class="one.icon" />{{ t(one.text) }}</button>
        <div v-if="leaving" class="border-t border-warm-200 dark:border-warm-700 my-1" />
      </template>
      <button v-if="leaving" role="menuitem" class="w-full text-left px-3 py-1.5 hover:bg-warm-200/60 dark:hover:bg-warm-800 flex items-center gap-2" :data-test="`rail-${leaving.id}`" @click="emitAndClose('leave', leaving.id)">
        <span :class="leaving.id === 'save-team' ? 'i-carbon-network-4' : 'i-carbon-bee'" />
        {{ leaving.label }}
      </button>
      <div class="border-t border-warm-200 dark:border-warm-700 my-1" />
      <button role="menuitem" class="w-full text-left px-3 py-1.5 hover:bg-warm-200/60 dark:hover:bg-warm-800 flex items-center gap-2" :disabled="!chatOpen && !inspectorOpen" :class="{ 'opacity-50 cursor-not-allowed': !chatOpen && !inspectorOpen }" @click="emitAndClose('detach')">
        <span class="i-carbon-connection-signal-off" />
        {{ t("shell.rail.detachAll") }}
      </button>
      <button role="menuitem" class="w-full text-left px-3 py-1.5 hover:bg-warm-200/60 dark:hover:bg-warm-800 flex items-center gap-2 text-coral" @click="emitAndClose('end')">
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
import { computed, ref } from "vue"

import { popOutInstance } from "@/features/shell/popout/useDesktopPopout"
import { leavingItem } from "@/features/shell/rail/running/railMenu"
import { useAboveSheet } from "@/design/sheet/layerZ"
import { useFloatingMenu } from "@/design/menu/useFloatingMenu"
import { markEntries } from "@/features/history/list/markEntries"
import ActionButtons from "@/ext/kinds/actions/ActionButtons.vue"
import { actionsFor } from "@/ext/kinds/actions/actions"
import { popoutWindowsSupported } from "@/platform/desktop/hostBridge"
import { useI18n } from "@/platform/i18n/i18n"

const props = defineProps({
  instance: { type: Object, required: true },
  name: { type: String, default: "" },
  position: { type: Object, default: () => ({ x: 0, y: 0 }) },
  chatOpen: { type: Boolean, default: false },
  inspectorOpen: { type: Boolean, default: false },
  marks: { type: Object, default: null },
})
const emit = defineEmits(["close", "toggle-chat", "toggle-inspector", "detach", "end", "leave", "mark"])
const { t } = useI18n()

const hasActions = computed(() => actionsFor("rail-item").length > 0)
const actionContext = () => ({ id: props.instance.id ?? "", name: props.instance.config_name || "" })

const leaving = computed(() => leavingItem(props.instance, t))
const canPopOut = computed(() => popoutWindowsSupported())

const above = useAboveSheet()
const backdropEl = ref(null)
const menuEl = ref(null)
useFloatingMenu({ backdropEl, menuEl, anchor: () => props.position, onClose: () => emit("close") })

function openInWindow() {
  void popOutInstance(props.instance)
  emit("close")
}

function mark(id) {
  emit("mark", id)
  emit("close")
}

function emitAndClose(name, ...what) {
  emit(name, ...what)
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
