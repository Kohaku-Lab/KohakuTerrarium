<template>
  <Teleport to="body">
    <div ref="backdropEl" class="kt-tap fixed inset-0 z-[60]" @pointerdown.self="$emit('close')" @contextmenu.prevent.stop.self="$emit('close')">
      <div ref="menuEl" class="graph-menu absolute rounded-lg border border-solid border-warm-200 dark:border-warm-700 bg-white dark:bg-warm-900 shadow-xl py-1 kt-text-body" :aria-label="signsShown(title) || t('common.more')" role="menu" @contextmenu.prevent.stop>
        <div v-if="title" class="px-3 pt-1 pb-1.5 kt-text-micro text-warm-500 truncate">{{ signsShown(title) }}</div>
        <template v-for="item in items" :key="item.id">
          <div v-if="item.divider" class="my-1 border-t border-warm-200 dark:border-warm-700" />
          <button v-else role="menuitem" class="w-full flex items-center gap-2 px-3 py-1.5 text-left disabled:opacity-40 disabled:cursor-default" :class="item.danger ? 'text-coral hover:bg-coral/10' : 'text-warm-700 dark:text-warm-200 hover:bg-warm-200/60 dark:hover:bg-warm-800'" :disabled="item.disabled" @click="$emit('pick', item.id)">
            <span :class="item.icon" class="shrink-0" />
            <span class="truncate">{{ item.label }}</span>
          </button>
        </template>
      </div>
    </div>
  </Teleport>
</template>

<script setup>
import { signsShown } from "@/design/format/signs"
import { ref, watch } from "vue"

import { useFloatingMenu } from "@/design/menu/useFloatingMenu"
import { useI18n } from "@/platform/i18n/i18n"

const { t } = useI18n()

const props = defineProps({
  x: { type: Number, required: true },
  y: { type: Number, required: true },
  flipY: { type: Number, default: null },
  align: { type: String, default: "start" },
  title: { type: String, default: "" },
  items: { type: Array, required: true },
})
const emit = defineEmits(["pick", "close"])

const backdropEl = ref(null)
const menuEl = ref(null)
const { updatePosition } = useFloatingMenu({ backdropEl, menuEl, anchor: () => props, gap: 8, onClose: () => emit("close") })
watch(() => props.items, updatePosition, { flush: "post" })
</script>

<style scoped>
.graph-menu {
  box-sizing: border-box;
  min-width: min(12rem, calc(100% - 16px));
  max-width: min(18rem, calc(100% - 16px));
  max-height: calc(100% - 16px);
  overflow: auto;
}
</style>
