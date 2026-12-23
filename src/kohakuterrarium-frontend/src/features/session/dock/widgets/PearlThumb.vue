<template>
  <img v-if="url" :src="url" :alt="pearl.title" class="w-full h-full object-cover" />
  <span v-else class="i-carbon-image text-2xl text-warm-400" />
</template>

<script setup>
import { onBeforeUnmount, ref, watch } from "vue"

import { pearlsAPI } from "@/features/canvas/store/pearlsApi"

/** The latest version of an image pearl, as a thumbnail. */
const props = defineProps({ pearl: { type: Object, required: true } })

const url = ref("")
let request = 0

function show(next) {
  if (url.value.startsWith("blob:")) URL.revokeObjectURL(url.value)
  url.value = next
}

watch(
  () => props.pearl.latest.version_id,
  async (versionId) => {
    const mine = ++request
    const next = await pearlsAPI.image(props.pearl.scope, props.pearl.pearl_id, versionId).catch(() => "")
    if (mine === request) show(next)
    else if (next.startsWith("blob:")) URL.revokeObjectURL(next)
  },
  { immediate: true },
)
onBeforeUnmount(() => {
  request++
  show("")
})
</script>
