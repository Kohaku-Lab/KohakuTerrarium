<template>
  <img v-if="url" ref="el" class="kt-see-through" :src="url" :alt="pearl.title" @error="onError" />
  <span v-else-if="why" ref="el" class="px-3 text-center kt-text-caption text-warm-500" role="status">{{ why }}</span>
  <span v-else ref="el" class="w-full h-full grid place-items-center"><span class="i-carbon-image text-2xl text-warm-400" /></span>
</template>

<script setup>
import { onBeforeUnmount, ref, watch } from "vue"

import { useNearView } from "@/design/dom/useNearView"
import { pearlsAPI, savedPicture } from "@/features/canvas/store/pearlsApi"
import { useMediaResolver } from "@/features/markdown/media/mediaResolver"

/**
 * An image pearl, read once it is near the screen: the version `versionId`, or the latest one.
 * While the machine that has it is away, it says so.
 */
const props = defineProps({
  pearl: { type: Object, required: true },
  versionId: { type: String, default: "" },
})

const el = ref(null)
const near = useNearView(el, ref(document))
const media = useMediaResolver()
const url = ref("")
const why = ref("")
let request = 0
let loaded = ""

function show(next) {
  if (url.value.startsWith("blob:")) URL.revokeObjectURL(url.value)
  url.value = next
  why.value = ""
}

/** The picture of a version by its place in the session, for one that the creature does not give. */
function placeOf(versionId) {
  const { scope, versions } = props.pearl
  const artifact = versions?.find((version) => version.ids.includes(versionId))?.artifact
  return artifact ? savedPicture({ session: scope.session, artifact }) : ""
}

async function load(versionId) {
  if (!versionId || versionId === loaded) return
  loaded = versionId
  const mine = ++request
  const next = await pearlsAPI.image(props.pearl.scope, props.pearl.pearl_id, versionId).catch(() => placeOf(versionId))
  if (mine === request) show(next)
  else if (next.startsWith("blob:")) URL.revokeObjectURL(next)
}

async function onError() {
  const mine = request
  const said = await media.whyNot?.(url.value)
  if (mine !== request) return
  show("")
  why.value = said || ""
}

const wanted = () => near.value && (props.versionId || props.pearl.latest.version_id)
watch(wanted, load, { immediate: true })
if (media.again)
  watch(media.again, () => {
    if (url.value) return
    why.value = ""
    loaded = ""
    void load(wanted())
  })
onBeforeUnmount(() => {
  request++
  show("")
})
</script>
