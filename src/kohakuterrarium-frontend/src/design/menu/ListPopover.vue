<template>
  <ElPopover v-bind="$attrs" :visible="visible" trigger="click" :hide-after="0" @update:visible="$emit('update:visible', $event)" @before-enter="entered = true">
    <template #reference><slot name="reference" /></template>
    <div ref="bodyEl"><slot /></div>
  </ElPopover>
</template>

<script setup>
import { ref, watch } from "vue"
import { ElPopover } from "element-plus"

import { useLayer } from "@/design/dom/useLayer"

/** A popover of Element Plus that a click on `reference` opens, as a layer over the page: Escape closes it wherever the focus is. */
defineOptions({ inheritAttrs: false })
const props = defineProps({ visible: { type: Boolean, default: false } })
const emit = defineEmits(["update:visible"])

const bodyEl = ref(null)
// It can take the focus only once it is drawn.
const entered = ref(false)
watch(
  () => props.visible,
  (on) => on || (entered.value = false),
)
useLayer(bodyEl, { close: () => emit("update:visible", false), active: () => props.visible && entered.value })
</script>
