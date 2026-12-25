<template>
  <div data-test="setup-key-pages">
    <p :class="HINT">{{ t("connect.key.where") }}</p>
    <div class="flex flex-wrap gap-x-3">
      <button v-for="page in pages" :key="page.id" type="button" :class="LINK" :data-control="`setup.key-page:${page.id}`" :data-test="`setup-key-page-${page.id}`" @click="openExternal(page.url)">{{ page.name }}</button>
    </div>
  </div>
</template>

<script setup>
import { HINT, LINK } from "@/features/accounts/hosts/fields/styles"
import { openExternal } from "@/platform/links/openLinks"
import { useI18n } from "@/platform/i18n/i18n"

/** The pages of the companies where a key is made, `{id, name, url}` each. */
defineProps({ pages: { type: Array, required: true } })

const { t } = useI18n()
</script>
