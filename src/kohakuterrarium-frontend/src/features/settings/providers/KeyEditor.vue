<template>
  <form class="flex flex-wrap items-center gap-2" @submit.prevent="$emit('save')">
    <SecretInput small revealable class="flex-1 basis-52 max-w-md" :model-value="modelValue" :placeholder="t('settings.keys.enterKey')" :aria-label="`${t('settings.keys.enterKey')}: ${name}`" :data-control="`key.field:${name}`" :data-control-as="isNew ? 'provider.key-field' : null" @update:model-value="$emit('update:modelValue', $event)" @keydown.enter.prevent="$emit('save')" />
    <KButton size="sm" variant="primary" :data-control="`key.save:${name}`" :data-control-as="isNew ? 'provider.key-save' : null" :disabled="!modelValue" @click="$emit('save')">{{ t("common.save") }}</KButton>
    <KButton v-if="mayLack" size="sm" data-testid="no-key" @click="$emit('no-key')">{{ t("settings.providers.noKeyNeeded") }}</KButton>
    <KButton size="sm" variant="ghost" @click="$emit('cancel')">{{ t("common.cancel") }}</KButton>
    <KeyPlace :place="place" class="basis-full" />
  </form>
</template>

<script setup>
import KButton from "@/design/ActionButton.vue"
import KeyPlace from "@/features/settings/providers/KeyPlace.vue"
import SecretInput from "@/design/settings/SecretInput.vue"
import { useI18n } from "@/platform/i18n/i18n"

/** The field for the key of the provider `name`. `isNew`: it was just made, so a guide finds it without its name; `mayLack`: it may need no key. */
defineProps({
  name: { type: String, required: true },
  modelValue: { type: String, default: "" },
  place: { type: String, default: "" }, // where the server keeps it, as in `KeyPlace`
  isNew: Boolean,
  mayLack: Boolean,
})
defineEmits(["update:modelValue", "save", "no-key", "cancel"])

const { t } = useI18n()
</script>
