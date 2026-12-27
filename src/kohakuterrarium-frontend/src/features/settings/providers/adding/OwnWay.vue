<template>
  <div data-place="own-providers">
    <button v-if="!form.shown" type="button" :class="LINK" class="-ml-1" data-control="provider.add" data-test="provider-own" @click="form.open()">{{ t("settings.providers.addCustom") }}</button>
    <OwnForm v-else :form="form" />
  </div>
</template>

<script setup>
import { LINK } from "@/features/accounts/hosts/fields/styles"
import OwnForm from "@/features/settings/providers/adding/OwnForm.vue"
import { useI18n } from "@/platform/i18n/i18n"

/** A quiet line that opens the whole form of a provider of one's own, `form` of `useOwnProvider`. */
defineProps({ form: { type: Object, required: true } })

const { t } = useI18n()
</script>
