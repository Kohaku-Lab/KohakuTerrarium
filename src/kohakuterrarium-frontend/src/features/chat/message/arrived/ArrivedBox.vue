<template>
  <div class="border-t">
    <div ref="boxEl" class="px-3 py-2 overflow-y-auto" :class="whole ? '' : 'max-h-[70cqh]'" data-test="arrived-box"><slot /></div>
    <WholeButton v-if="overflows && !whole" class="px-3 w-full" @open="whole = true" />
  </div>
</template>

<script setup>
import { ref } from "vue"

import { useOverflows } from "@/design/dom/useOverflows"
import WholeButton from "./WholeButton.vue"

/** The opened part of a row that tells what came: as tall as its text up to most of the chat, and by its button to the end. */
const whole = ref(false)
const boxEl = ref(null)
const overflows = useOverflows(boxEl)
</script>
