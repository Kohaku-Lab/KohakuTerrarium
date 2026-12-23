<template>
  <img v-if="url" ref="el" :src="url" :alt="pearl.title" />
  <span v-else ref="el" class="i-carbon-image text-2xl text-warm-400" />
</template>

<script setup>
import { onBeforeUnmount, ref, watch } from "vue"

import { useNearView } from "@/design/dom/useNearView"
import { pearlsAPI } from "@/features/canvas/store/pearlsApi"

/** An image pearl, read once it is near the screen: the version `versionId`, or the latest one. */
const props = defineProps({
  pearl: { type: Object, required: true },
  versionId: { type: String, default: "" },
})

const el = ref(null)
const near = useNearView(el, ref(document))
const url = ref("")
let request = 0
let loaded = ""

function show(next) {
  if (url.value.startsWith("blob:")) URL.revokeObjectURL(url.value)
  url.value = next
}

watch(
  () => near.value && (props.versionId || props.pearl.latest.version_id),
  async (versionId) => {
    if (!versionId || versionId === loaded) return
    loaded = versionId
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
