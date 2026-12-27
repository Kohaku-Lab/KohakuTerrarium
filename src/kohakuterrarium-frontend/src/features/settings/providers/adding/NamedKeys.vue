<template>
  <div v-if="providers.lacking.length" class="flex flex-col gap-2" data-place="keys" data-test="provider-names">
    <button v-if="!always" type="button" :class="LINK" class="self-start -ml-1 flex items-center gap-1.5" :aria-expanded="open" data-control="keys.unfold" data-test="keys-fold-toggle" @click="open = !open">{{ t("settings.providers.showUnconfigured", { n: providers.lacking.length }) }}<span :class="open ? 'i-carbon-chevron-up' : 'i-carbon-chevron-down'" aria-hidden="true" /></button>
    <div v-if="open || always">
      <div v-for="backend in providers.lacking" :key="backend.name" class="py-1.5 min-h-11 flex flex-col justify-center gap-2" :data-place="`provider:${backend.name}`" :data-test="`provider-name-${backend.name}`">
        <div class="flex items-center gap-3">
          <span class="flex-1 min-w-0 kt-text-body text-warm-800 dark:text-warm-100">{{ nameOf(backend, t) }}</span>
          <KButton v-if="providers.editing !== backend.name" size="sm" :aria-label="`${t('settings.keys.setKey')}: ${nameOf(backend, t)}`" :data-control="`key.edit:${backend.name}`" @click="providers.editKey(backend.name)">{{ t("settings.keys.setKey") }}</KButton>
        </div>
        <KeyEditor v-if="providers.editing === backend.name" :model-value="providers.typed" :name="backend.name" :place="providers.keysPlace" @update:model-value="providers.type" @save="save(backend)" @cancel="providers.editKey('')" />
      </div>
    </div>
  </div>
</template>

<script setup>
import { ref, watch } from "vue"

import KButton from "@/design/ActionButton.vue"
import { LINK } from "@/features/accounts/hosts/fields/styles"
import { step } from "@/features/pointing/pointing"
import { nameOf } from "@/features/settings/providers/entries/names"
import KeyEditor from "@/features/settings/providers/KeyEditor.vue"
import { useI18n } from "@/platform/i18n/i18n"

/** The providers KT knows by name that have no key yet, behind a quiet line unless they stand there `always`. One whose key is being typed unfolds them. Emits `saved` with the provider. */
const props = defineProps({
  providers: { type: Object, required: true }, // of `useProviders`
  always: Boolean,
})
const emit = defineEmits(["saved"])

const { t } = useI18n()
const open = ref(false)
watch(
  () => props.providers.editing || step.value?.control.startsWith("key.edit:"),
  (asked) => asked && (open.value = true),
  { immediate: true },
)

async function save(backend) {
  if (await props.providers.saveKey(backend.name)) emit("saved", backend)
}
</script>
