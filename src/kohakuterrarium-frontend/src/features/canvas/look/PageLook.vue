<template>
  <iframe v-if="srcdoc" ref="frame" class="page-look" :class="{ 'is-drawn': drawn }" sandbox="allow-scripts" referrerpolicy="no-referrer" tabindex="-1" :title="detail.title" :srcdoc="srcdoc" @load="onLoad" />
</template>

<script setup>
import { onBeforeUnmount, onMounted, ref } from "vue"

import { takeTurn } from "@/features/canvas/look/looks"
import { createAppBridge } from "@/features/chat/widgets/app/appBridge"
import { buildSrcdoc, readTheme } from "@/features/chat/widgets/app/appDocument"
import { gemsReady } from "@/features/chat/widgets/app/page/gems/gems"
import { usePageHostsStore } from "@/features/chat/widgets/app/page/pageHosts"
import { createPagePictures } from "@/features/chat/widgets/app/page/pagePictures"
import { useMediaResolver } from "@/features/chat/markdown/mediaResolver"

/**
 * A page of a creature as a small picture: it runs in the same closed frame as on the canvas,
 * with its data and state, until it has drawn itself, and then stands still. What it does here
 * is not kept and reaches nobody.
 */
const props = defineProps({
  pearlId: { type: String, required: true },
  // As `pearlsAPI.version` answers.
  detail: { type: Object, required: true },
  width: { type: Number, required: true },
  height: { type: Number, required: true },
})

const LONGEST_TURN_MS = 5000
const frame = ref(null)
const srcdoc = ref("")
const drawn = ref(false)
const theme = readTheme()
const hosts = usePageHostsStore()
let isGone = false
let release = () => {}
let timer = null

const { html, data = null, state, title, allowed_hosts: allowed } = props.detail
const pictures = createPagePictures(useMediaResolver(), (name) => `${html}${JSON.stringify(data)}`.includes(name))
const init = { widgetId: props.pearlId, title, data, state: state || {}, theme, viewport: { width: props.width, height: props.height, mode: "canvas" }, locale: globalThis.navigator?.language || "en" }
const bridge = createAppBridge({ getFrame: () => frame.value, getWidget: () => null, host: null, getInit: () => init, getPicture: pictures.get })

function onLoad() {
  drawn.value = true
  release()
}

onMounted(async () => {
  globalThis.addEventListener("message", bridge.handleMessage)
  const [done] = await Promise.all([takeTurn(), hosts.ready(), gemsReady(html).catch(() => {})])
  if (isGone) return done()
  release = done
  timer = setTimeout(done, LONGEST_TURN_MS)
  srcdoc.value = buildSrcdoc({ html, hosts: [...(allowed || []), ...hosts.of(props.pearlId)], init, theme, resting: true })
})
onBeforeUnmount(() => {
  isGone = true
  globalThis.removeEventListener("message", bridge.handleMessage)
  clearTimeout(timer)
  release()
})
</script>

<style scoped>
.page-look {
  display: block;
  width: 100%;
  height: 100%;
  border: 0;
  opacity: 0;
  transition: opacity 0.2s;
}
.page-look.is-drawn {
  opacity: 1;
}
</style>
