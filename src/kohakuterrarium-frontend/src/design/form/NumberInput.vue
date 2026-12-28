<template>
  <el-input-number ref="field" />
</template>

<script setup>
import { onMounted, onUpdated, ref } from "vue"

/** Element Plus's number field. Its step is for the arrows; the browser takes every number typed between two steps. */
const field = ref(null)

function anyStep() {
  field.value?.$el?.querySelector?.("input")?.setAttribute("step", "any")
}
onMounted(anyStep)
onUpdated(anyStep)
</script>
