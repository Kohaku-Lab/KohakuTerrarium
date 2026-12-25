<template>
  <!-- Above the picture viewer, which covers the whole window. -->
  <div ref="backdropEl" class="fixed inset-0 z-[10001]" @click.stop="emit('close')" @contextmenu.prevent.stop="emit('close')">
    <div ref="menuEl" class="kt-v2-float kt-v2-edge absolute min-w-48 max-w-72 p-1 rounded-xl border shadow-lg kt-text-body" :aria-label="picture.alt || t('common.more')" role="menu" data-test="picture-menu" @click.stop @contextmenu.prevent.stop>
      <button v-for="row in ROWS" :key="row.id" type="button" role="menuitem" class="w-full min-h-8 flex items-center gap-2.5 px-2.5 rounded-lg border-0 bg-transparent text-left text-warm-800 dark:text-warm-100 hover:bg-warm-200/60 dark:hover:bg-warm-800" :data-test="`picture-${row.id}`" @click="choose(row)">
        <span :class="row.icon" class="w-4 text-center text-warm-500 shrink-0" /><span class="truncate">{{ t(row.label) }}</span>
      </button>
    </div>
  </div>
</template>

<script setup>
import { ElMessage } from "element-plus"
import { ref } from "vue"

import { useFloatingMenu } from "@/design/menu/useFloatingMenu"
import { base64Of, pictureBytes, pictureName } from "@/features/pictures/picture"
import { copyImage, saveBlob } from "@/platform/clipboard/clipboardMedia"
import { openPictureWindow, savePicture } from "@/platform/desktop/hostBridge"
import { openImageLightbox } from "@/platform/links/imageLightbox"
import { wholePicture } from "@/platform/links/smallPicture"
import { isExternalUrl, openExternal } from "@/platform/links/openLinks"
import { useI18n } from "@/platform/i18n/i18n"

/** What can be done with the picture under the pointer: copy it, save it, show it in a window of its own. */
const props = defineProps({
  /** The `<img>` or `<canvas>` that shows it. */
  picture: { type: Element, required: true },
  anchor: { type: Object, required: true },
})
const emit = defineEmits(["close"])
const { t } = useI18n()

const ROWS = [
  { id: "copy", icon: "i-carbon-copy", label: "picture.copy", run: copy },
  { id: "save", icon: "i-carbon-download", label: "picture.saveAs", run: save },
  { id: "window", icon: "i-carbon-launch", label: "picture.openWindow", run: show },
]

const backdropEl = ref(null)
const menuEl = ref(null)
useFloatingMenu({ backdropEl, menuEl, anchor: () => props.anchor, onClose: () => emit("close") })

// Read while the menu opens: the page may take the picture away before a row is chosen.
const { picture } = props
const address = wholePicture(picture.currentSrc || picture.src || "")
const shown = [picture.naturalWidth || picture.width, picture.naturalHeight || picture.height]
const bytes = pictureBytes(picture)
bytes.catch(() => {})

/** A message that the picture viewer does not cover. */
const say = (type, message) => ElMessage({ type, message, zIndex: 10002 })

function choose(row) {
  emit("close")
  void row.run()
}

async function copy() {
  try {
    await copyImage(bytes)
    say("success", t("pearl.copied"))
  } catch {
    say("error", t("pearl.copyFailed"))
  }
}

/** The bytes with their name, or null after saying that they cannot be read. */
async function file() {
  try {
    const blob = await bytes
    return { blob, name: pictureName(picture, blob.type), data: await base64Of(blob) }
  } catch {
    say("error", t("picture.unreadable"))
    return null
  }
}

async function save() {
  const taken = await file()
  if (!taken) return
  const { blob, name, data } = taken
  const extension = name.split(".").pop()
  const saved = await savePicture({
    title: t("picture.saveAs"),
    fileName: name,
    filters: [{ name: extension.toUpperCase(), extensions: [extension] }],
    data,
  })
  if (!saved) saveBlob(blob, name)
  else if (saved.error) say("error", t("picture.saveFailed", { reason: saved.error }))
}

/** The size of a window that shows the whole picture and leaves room on the screen. */
function windowSize() {
  const [width, height] = shown.map((side) => side || 800)
  const { availWidth, availHeight } = window.screen
  const scale = Math.min(1, (availWidth * 0.8) / width || 1, (availHeight * 0.8) / height || 1)
  return {
    width: Math.max(360, Math.round(width * scale)),
    height: Math.max(240, Math.round(height * scale)),
  }
}

async function show() {
  if (isExternalUrl(address) && !(await bytes.catch(() => null))) return openExternal(address)
  const taken = await file()
  if (!taken) return
  const { blob, name, data } = taken
  const dark = document.documentElement.classList.contains("dark")
  const spec = { title: name, type: blob.type, data, dark, ...windowSize() }
  if (!(await openPictureWindow(spec))) openImageLightbox(address || URL.createObjectURL(blob))
}
</script>
