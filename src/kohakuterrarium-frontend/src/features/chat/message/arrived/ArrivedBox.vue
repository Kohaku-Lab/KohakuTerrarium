<template>
  <div class="border-t">
    <div ref="boxEl" class="px-3 py-2 overflow-y-auto max-h-[70cqh]" data-test="arrived-box"><slot /></div>
    <WholeButton v-if="overflows" class="px-3 w-full" @open="openWindow(all())" />
  </div>
</template>

<script setup>
import { ref } from "vue"

import { useOverflows } from "@/design/dom/useOverflows"
import { useWhole } from "@/features/chat/whole/useWhole"
import WholeButton from "@/features/chat/whole/WholeButton.vue"

/** The opened part of a row that tells what came: as tall as its text up to most of the chat. `all()` gives the props of the window with all of it. */
defineProps({ all: { type: Function, required: true } })

const boxEl = ref(null)
const overflows = useOverflows(boxEl)
const openWindow = useWhole()
</script>
