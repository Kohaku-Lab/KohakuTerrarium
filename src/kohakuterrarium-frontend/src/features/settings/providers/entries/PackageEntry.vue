<template>
  <ProviderEntry :id="backend.name" :name="nameOf(backend, t)" :state="{ kind: 'ready', text: t('providers.state.ready') }" :note="t('settings.providers.fromPackage', { name: backend.package })" :items="[{ id: 'package', label: t('providers.do.library'), run: openLibrary }]" />
</template>

<script setup>
import { nameOf } from "@/features/settings/providers/entries/names"
import ProviderEntry from "@/features/settings/providers/ProviderEntry.vue"
import { useTabsStore } from "@/state/tabs/tabs"
import { useI18n } from "@/platform/i18n/i18n"

/** A provider that comes with a package and looks after its login itself. */
defineProps({ backend: { type: Object, required: true } })

const { t } = useI18n()
const openLibrary = () => useTabsStore().openTab({ kind: "catalog", id: "catalog", view: "installed" })
</script>
