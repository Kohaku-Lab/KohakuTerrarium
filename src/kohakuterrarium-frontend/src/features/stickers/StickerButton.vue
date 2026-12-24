<template>
  <button type="button" class="kt-sticker-button" :title="t('stickers.title')" :aria-label="t('stickers.title')" aria-haspopup="dialog" :aria-expanded="open" data-test="stickers-open" @mousedown.prevent @click.stop="open = !open"><span class="i-carbon-face-satisfied scale-90 text-warm-500" /></button>
</template>

<script setup>
import { useI18n } from "@/platform/i18n/i18n"

/** Opens the stickers of a message box. The round face fills more of its square than the pictures beside it, so it is drawn smaller. */
const open = defineModel("open", { type: Boolean, required: true })
const { t } = useI18n()
</script>
