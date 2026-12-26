<template>
  <div v-if="!elsewhere" class="relative overflow-hidden rounded-xl bg-black aspect-square max-h-80 w-full" data-test="qr-camera">
    <video ref="video" class="w-full h-full object-cover" :class="playing || 'invisible'" playsinline muted />
    <span class="absolute inset-[18%] rounded-2xl border-2 border-solid border-white/80 pointer-events-none" />
    <button type="button" class="absolute bottom-3 left-1/2 -translate-x-1/2 h-11 px-4 rounded-full border-none bg-black/65 text-white kt-text-body whitespace-nowrap" @click="$emit('cancel')">{{ t("common.cancel") }}</button>
  </div>
</template>

<script setup>
import { nextTick, onBeforeUnmount, onMounted, ref } from "vue"

import { phoneScan, phoneScans, qrReader } from "@/features/accounts/hosts/add/scan"
import { useI18n } from "@/platform/i18n/i18n"

/** The camera until it sees a QR code, whose text goes out with `found`. In the app of a phone a screen of the phone looks, where it has one. */
const emit = defineEmits(["found", "cancel", "failed"])
const LOOK_EVERY_MS = 250

const { t } = useI18n()
const video = ref(null)
// Before that a WebView draws a sign for a film into it.
const playing = ref(false)
const elsewhere = ref(phoneScans())
let stream = null
let timer = 0
let here = true

const release = () => stream?.getTracks().forEach((track) => track.stop())

async function look(read) {
  const text = await read(video.value).catch(() => "")
  if (!here) return
  if (text) emit("found", text)
  else timer = setTimeout(look, LOOK_EVERY_MS, read)
}

onMounted(async () => {
  if (elsewhere.value) {
    const text = await phoneScan()
    if (!here) return
    if (text !== null) return text ? emit("found", text) : emit("cancel")
    elsewhere.value = false
    await nextTick()
  }
  try {
    const reader = qrReader()
    stream = await navigator.mediaDevices.getUserMedia({ video: { facingMode: "environment" } })
    if (!here) return release()
    video.value.srcObject = stream
    await video.value.play()
    playing.value = true
    look(await reader)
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
