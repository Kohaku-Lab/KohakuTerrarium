<template>
  <button v-if="wayOn" type="button" class="ml-2 min-h-8 px-2 rounded-md border-none bg-transparent kt-text-body font-medium text-iolite dark:text-iolite-light underline" data-test="other-address" @click="wayOn.go()">{{ t(wayOn.text) }}</button>
</template>

<script setup>
import { wayOn } from "@/features/accounts/hosts/places/useAppPlace"
import { useI18n } from "@/platform/i18n/i18n"

/** In the bar of a silent address: the way on, while the text here waits for the user. */
const { t } = useI18n()
</script>
