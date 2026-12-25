<template>
  <img v-if="media.url.value" :src="media.url.value" alt="" loading="lazy" draggable="false" data-kt-decor />
</template>

<script setup>
import { useMediaResource } from "@/features/markdown/media/mediaResolver"
import { stickerPicture } from "@/features/stickers/api"

/** The picture of a sticker by its key. */
const props = defineProps({ sticker: { type: String, required: true } })
const media = useMediaResource(() => stickerPicture(props.sticker), { kind: "image" })
</script>
