<template>
  <form class="flex gap-2" @submit.prevent="send">
    <SecretInput v-model="key" :class="INPUT" class="flex-1" :placeholder="t('companies.paste')" :aria-label="t('companies.paste')" :data-control="named ? 'setup.value:key' : null" data-test="setup-paste-key" />
    <button type="submit" :class="SECONDARY" :disabled="!key.trim()" :data-control="named ? 'setup.send' : null" data-test="setup-paste-send">{{ t("setup.value.send") }}</button>
  </form>
</template>

<script setup>
import { ref } from "vue"

import SecretInput from "@/design/settings/SecretInput.vue"
import { INPUT, SECONDARY } from "@/features/accounts/hosts/fields/styles"
import { useI18n } from "@/platform/i18n/i18n"

/** A key of any company, which KT tells by how it begins. Emits `send` with it. */
defineProps({ named: Boolean }) // whether a guide means this field by the names of the key's field
const emit = defineEmits(["send"])

const { t } = useI18n()
const key = ref("")
function send() {
  if (key.value.trim()) emit("send", key.value.trim())
}
</script>
