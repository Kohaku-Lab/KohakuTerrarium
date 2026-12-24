<template>
  <ChatCard ref="cardEl" :icon="place === BROWSER ? 'i-carbon-earth' : 'i-carbon-screen'" :title="title" :detail="detail" :old="!live && !hasPicture" data-testid="screen-card" @click="open">
    <template v-if="roomy" #picture>
      <img v-if="keptUrl" v-show="loaded" :src="keptUrl" alt="" data-testid="screen-card-kept" @load="loaded = true" @error="loaded = false" />
      <canvas v-show="painted" ref="el" />
      <span v-if="!loaded && !painted" class="w-full h-full grid place-items-center"><span class="text-2xl text-warm-400" :class="withheld ? 'i-carbon-view-off' : 'i-carbon-screen'" /></span>
    </template>
  </ChatCard>
</template>

<script setup>
import { computed, ref, watch } from "vue"

import { useNearView } from "@/design/dom/useNearView"
import ChatCard from "@/features/canvas/cards/ChatCard.vue"
import { useMediaResolver } from "@/features/chat/markdown/mediaResolver"
import { BROWSER, useScreenLink } from "@/features/chat/tools/screen/screenLink"
import { useV2T } from "@/features/session/model/v2Strings"
import { stepText } from "@/features/session/side/screen/stepWords"
import { useScreenStream } from "@/features/session/side/screen/useScreenStream"
import { useI18n } from "@/platform/i18n/i18n"

/**
 * The screen at `place` that a turn works at: what is on it now, about once a second while the
 * card is on the page, and what the creature does there. When the turn is over, `kept` is what
 * was on it then. A click opens the screen beside the chat. `creature`: another one than the chat's.
 */
const props = defineProps({
  place: { type: String, default: "" },
  kept: { type: Object, default: null },
  creature: { type: String, default: undefined },
})

const EVERY_MS = 1000
/** The largest a picture is drawn in the card. */
const ROOM = [512, 224]

const { t } = useI18n()
const words = useV2T()
const link = useScreenLink()
const media = useMediaResolver()
const cardEl = ref(null)
const el = ref(null)
const near = useNearView(
  computed(() => cardEl.value?.$el),
  ref(document),
  { margin: 0 },
)
const live = computed(() => !props.kept)
const path = computed(() => (live.value && near.value ? link.pathOf(props.place, props.creature) : ""))
const { picture, screen, fit } = useScreenStream(path, { every: EVERY_MS, card: true })

const drawn = ref(false)
const loaded = ref(false)
const now = ref(null)
const hidden = computed(() => live.value && now.value?.running && now.value.private !== false)
const hasPicture = computed(() => Boolean(props.kept?.picture))
const withheld = computed(() => (props.kept ? props.kept.private : now.value?.private) === true)
const painted = computed(() => drawn.value && !loaded.value && !hidden.value && (live.value || hasPicture.value))
const keptUrl = computed(() => (hasPicture.value ? media.resolveMedia(props.kept.picture) : ""))
/** Room for a picture from when the screen runs, and until the end, so that nothing below it moves. */
const ran = ref(false)
const roomy = computed(() => ran.value || hasPicture.value)

watch(screen, (state) => {
  if (state) now.value = state
  if (state?.running) ran.value = true
})
watch(
  () => String(screen.value?.size || ""),
  () => {
    const size = screen.value?.size || []
    if (size.length !== 2) return
    const dots = window.devicePixelRatio || 1
    const share = Math.min(1, ...size.map((side, i) => (ROOM[i] * dots) / side))
    fit(size.map((side) => Math.round(side * share)))
  },
)
watch(
  [picture, hidden, el],
  ([bitmap]) => {
    if (!bitmap || hidden.value || !el.value) return
    el.value.width = bitmap.width
    el.value.height = bitmap.height
    el.value.getContext("2d")?.drawImage(bitmap, 0, 0)
    drawn.value = true
  },
  { flush: "post" },
)

const about = computed(() => props.kept || now.value || {})
const called = computed(() => (props.place ? t(`computer.place.${props.place}`) : words("side.screen.title")))
const title = computed(() => (props.place === BROWSER && about.value.title) || called.value)
const address = computed(() => (about.value.url || "").replace(/^https?:\/\//, "").replace(/\/$/, ""))
const step = computed(() => {
  if (!live.value || !now.value?.running) return null
  return (now.value.doing ? now.value.step : now.value.past?.at(-1)) || null
})
const doing = computed(() => stepText(step.value, props.place, words))
const detail = computed(() => {
  // that it opens a page already names the address
  const opens = doing.value && step.value.kind === "open" && step.value.target
  const where = props.place !== BROWSER ? about.value.title : opens ? "" : address.value
  const parts = [props.creature, doing.value, where].filter(Boolean)
  return parts.join(" · ") || (title.value === called.value ? "" : called.value)
})

const open = () => link.open(props.place, props.kept ? keptUrl.value : null, props.creature)
</script>
