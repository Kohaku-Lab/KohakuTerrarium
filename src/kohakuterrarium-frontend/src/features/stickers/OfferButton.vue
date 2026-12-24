<template>
  <div class="flex flex-col items-center gap-1.5">
    <button type="button" class="offer" :disabled="working" data-test="stickers-download" @click="get"><span :class="working ? 'i-carbon-circle-dash animate-spin' : 'i-carbon-download'" />{{ t(working ? "stickers.loading" : error ? "stickers.again" : "stickers.download", { size }) }}</button>
    <p v-if="error" class="m-0 kt-text-caption text-coral-shadow dark:text-coral-light" role="alert">{{ error }}</p>
  </div>
</template>

<script setup>
import { computed, ref } from "vue"

import { downloadStickers } from "@/features/stickers/store"
import { apiErrorDetail } from "@/platform/api/apiErrors"
import { useI18n } from "@/platform/i18n/i18n"

/** Gets KT's own stickers; `offer` is what the server says of them. */
const props = defineProps({ offer: { type: Object, default: null } })

const { t } = useI18n()
const asked = ref(false)
const error = ref("")
const working = computed(() => asked.value || !!props.offer?.running)
const size = computed(() => `${Math.max(1, Math.round((props.offer?.bytes || 0) / 1e6))} MB`)

async function get() {
  asked.value = true
  error.value = ""
  try {
    await downloadStickers()
  } catch (err) {
    // 502: the server found nobody at the address; without an answer it is KT that is away.
    const away = !err?.response || err.response.status === 502
    error.value = away ? t("stickers.away") : t("stickers.failed", { why: apiErrorDetail(err) })
  } finally {
    asked.value = false
  }
}
</script>

<style scoped>
.offer {
  display: inline-flex;
  align-items: center;
  gap: 0.5rem;
  min-height: 2.5rem;
  padding: 0 1rem;
  border: 0;
  border-radius: 0.625rem;
  background: var(--kg-solid-iolite);
  color: #fff;
  font: inherit;
  font-size: var(--kt-fs-body);
  cursor: pointer;
}
.offer:hover:not(:disabled) {
  background: var(--kg-solid-iolite-hover);
}
.offer:disabled {
  opacity: 0.7;
  cursor: default;
}
</style>
