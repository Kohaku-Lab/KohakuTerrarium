<template>
  <div class="relative overflow-hidden rounded-xl bg-black aspect-square max-h-80 w-full" data-test="qr-camera">
    <video ref="video" class="w-full h-full object-cover" playsinline muted />
    <span class="absolute inset-[18%] rounded-2xl border-2 border-solid border-white/80 pointer-events-none" />
    <button type="button" class="absolute bottom-3 left-1/2 -translate-x-1/2 h-11 px-4 rounded-full border-none bg-black/65 text-white kt-text-body whitespace-nowrap" @click="$emit('cancel')">{{ t("common.cancel") }}</button>
  </div>
</template>

<script setup>
import { onBeforeUnmount, onMounted, ref } from "vue"

import { useI18n } from "@/platform/i18n/i18n"

/** The camera until it sees a QR code, whose text goes out with `found`. */
const emit = defineEmits(["found", "cancel", "failed"])
const LOOK_EVERY_MS = 250

const { t } = useI18n()
const video = ref(null)
let stream = null
let timer = 0
let here = true

const release = () => stream?.getTracks().forEach((track) => track.stop())

async function look(detector) {
  const codes = await detector.detect(video.value).catch(() => [])
  if (!here) return
  if (codes.length) emit("found", codes[0].rawValue)
  else timer = setTimeout(look, LOOK_EVERY_MS, detector)
}

onMounted(async () => {
  try {
    const detector = new window.BarcodeDetector({ formats: ["qr_code"] })
    stream = await navigator.mediaDevices.getUserMedia({ video: { facingMode: "environment" } })
    if (!here) return release()
    video.value.srcObject = stream
    await video.value.play()
    look(detector)
  } catch {
    if (here) emit("failed")
  }
})
onBeforeUnmount(() => {
  here = false
  clearTimeout(timer)
  release()
})
</script>
