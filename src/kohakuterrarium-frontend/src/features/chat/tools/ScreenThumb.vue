<template>
  <button v-if="seen" type="button" class="block w-40 rounded overflow-hidden border border-sapphire/20 dark:border-sapphire/25 hover:border-iolite/60" :title="t('chat.call.screen')" :aria-label="t('chat.call.screen')" data-testid="screen-thumb" @click.stop="emit('open')" @keydown.stop>
    <canvas ref="el" class="block w-full h-auto" />
  </button>
</template>

<script setup>
import { nextTick, onBeforeUnmount, onMounted, ref, watch } from "vue"

import { useScreenStream } from "@/features/session/side/screen/useScreenStream"
import { useI18n } from "@/platform/i18n/i18n"

/** What goes on at the screen at `path`, small and about once a second; a click opens the large view. */
const props = defineProps({ path: { type: String, default: "" } })
const emit = defineEmits(["open"])

const EVERY_MS = 1000
// A call that is over by then shows no picture.
const LATER_MS = 1000
const WIDTH = 160

const { t } = useI18n()
const el = ref(null)
const shownPath = ref("")
const { picture, seen, screen, fit } = useScreenStream(shownPath, { every: EVERY_MS })

let timer = 0
onMounted(() => {
  timer = setTimeout(
    () =>
      watch(
        () => props.path,
        (now) => (shownPath.value = now),
        { immediate: true },
      ),
    LATER_MS,
  )
})
onBeforeUnmount(() => clearTimeout(timer))

watch(
  () => String(screen.value?.size || ""),
  () => {
    const [width, height] = screen.value?.size || []
    const wide = Math.round(WIDTH * (window.devicePixelRatio || 1))
    if (width > wide) fit([wide, Math.round((height * wide) / width)])
  },
)
watch(picture, async (bitmap) => {
  if (!bitmap) return
  await nextTick()
  if (picture.value !== bitmap || !el.value) return
  el.value.width = bitmap.width
  el.value.height = bitmap.height
  el.value.getContext("2d")?.drawImage(bitmap, 0, 0)
})
</script>
