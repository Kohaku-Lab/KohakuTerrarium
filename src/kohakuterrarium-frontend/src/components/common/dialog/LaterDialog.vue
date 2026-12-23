<template>
  <ElementDialog v-if="used" v-bind="$attrs" :model-value="modelValue" @update:model-value="$emit('update:modelValue', $event)" @close="$emit('update:modelValue', false)">
    <template v-for="name in Object.keys($slots)" :key="name" #[name]="scope"><slot :name="name" v-bind="scope || {}" /></template>
  </ElementDialog>
</template>

<script setup>
import { toRef } from "vue"

import { ElementDialog } from "@/components/common/dialog/laterDialogs"
import { useOnce } from "@/composables/useOnce"

/** An `el-dialog` for the first screen: its code loads after that screen, and it draws from its first opening on. */
defineOptions({ inheritAttrs: false })
const props = defineProps({ modelValue: { type: Boolean, default: false } })
defineEmits(["update:modelValue"])

const used = useOnce(toRef(props, "modelValue"))
</script>
