<template>
  <div class="flex flex-col gap-2" :data-test="`company-key-${company.id}`">
    <div v-if="signIn" :data-test="`setup-source-${signIn.id}`">
      <button type="button" :class="PRIMARY" class="max-sm:w-full" :data-control="`setup.way:${signIn.id}`" @click="$emit('sign-in', signIn)">{{ signIn.title.text }}</button>
    </div>
    <form class="flex gap-2 max-sm:flex-col" @submit.prevent="send">
      <SecretInput ref="field" v-model="key" :class="INPUT" class="flex-1" :placeholder="t('companies.key', { name: company.name })" :aria-label="t('companies.key', { name: company.name })" data-control="setup.value:key" :data-control-as="`key.field:${company.id}`" data-test="setup-value-key" />
      <button type="submit" :class="signIn ? SECONDARY : PRIMARY" :disabled="!key.trim()" data-control="setup.send" :data-control-as="`key.save:${company.id}`" data-test="setup-value-send">{{ t("setup.value.send") }}</button>
    </form>
    <p v-if="company.note" class="m-0" :class="HINT" data-test="key-sites">{{ company.note }}</p>
    <slot />
    <div v-if="pages.length" class="flex flex-wrap items-center gap-x-3">
      <span :class="HINT">{{ t("connect.key.where") }}</span>
      <button v-for="({ page, host, site }, i) in pages" :key="page" type="button" :class="LINK" class="!whitespace-normal text-left [overflow-wrap:anywhere]" :data-control="i ? null : `setup.key-page:${company.id}`" :data-test="`setup-key-page-${company.id}`" @click="openExternal(page)">{{ [site, host].filter(Boolean).join(" ") }}<span class="i-carbon-launch ml-1 inline-block align-[-0.125em]" aria-hidden="true" /></button>
    </div>
  </div>
</template>

<script setup>
import { computed, onMounted, ref } from "vue"

import SecretInput from "@/design/settings/SecretInput.vue"
import { HINT, INPUT, LINK, PRIMARY, SECONDARY } from "@/features/accounts/hosts/fields/styles"
import { openExternal } from "@/platform/links/openLinks"
import { useI18n } from "@/platform/i18n/i18n"

/**
 * The place for the key of `company`, `{id, name, pages, note}`, and where one is made. `signIn` is the
 * way to sign in there instead. Emits `send` with the key and `sign-in` with that way; the slot
 * stands under the field.
 */
const props = defineProps({
  company: { type: Object, required: true },
  signIn: { type: Object, default: null },
})
const emit = defineEmits(["send", "sign-in"])

const { t } = useI18n()
const field = ref(null)
const key = ref("")
// A server of before names one page.
const pages = computed(() => (props.company.pages || [{ url: props.company.url }]).filter(({ url }) => url).map(({ url, site }) => ({ page: url, host: new URL(url).host, site })))

function send() {
  if (key.value.trim()) emit("send", key.value.trim())
}
onMounted(() => field.value?.focus({ preventScroll: true }))
</script>
