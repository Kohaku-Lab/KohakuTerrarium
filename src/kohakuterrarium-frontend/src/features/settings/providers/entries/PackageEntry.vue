<template>
  <ProviderEntry :id="backend.name" :name="nameOf(backend, t)" :state="{ kind: 'ready', text: t('providers.state.ready') }" :note="t('settings.providers.fromPackage', { name: backend.package })" :items="[plan.item, { id: 'package', label: t('providers.do.library'), run: openLibrary }]">
    <template v-if="plan.shown" #usage><PlanUsage v-bind="plan.shown" /></template>
  </ProviderEntry>
</template>

<script setup>
import PlanUsage from "@/features/settings/account/PlanUsage.vue"
import { nameOf } from "@/features/settings/providers/entries/names"
import { usePlanUsage } from "@/features/settings/providers/entries/usePlanUsage"
import ProviderEntry from "@/features/settings/providers/ProviderEntry.vue"
import { useTabsStore } from "@/state/tabs/tabs"
import { useI18n } from "@/platform/i18n/i18n"

/** A provider that comes with a package and looks after its login itself, on the machine `node`. */
const props = defineProps({
  backend: { type: Object, required: true },
  node: { type: String, required: true },
})

const { t } = useI18n()
const plan = usePlanUsage(
  () => props.backend,
  () => props.node,
  () => true,
)
const openLibrary = () => useTabsStore().openTab({ kind: "catalog", id: "catalog", view: "installed" })
</script>
