<template>
  <section class="kt-v2-card p-4 grid grid-cols-1 sm:grid-cols-2 gap-3">
    <KField v-if="!plain" :label="t('studio.creature.identity.name')">
      <KInput :model-value="config.name || ''" @update:model-value="$emit('patch', 'name', $event)" />
    </KField>
    <KField v-if="!plain" :label="t('studioApp.create.model')">
      <ModelField :config="config" @patch="(path, value) => $emit('patch', path, value)" />
    </KField>
    <KField :label="t('studio.creature.identity.description')" class="sm:col-span-2">
      <KInput :model-value="config.description || ''" :placeholder="t('studio.creature.identity.noDescription')" @update:model-value="$emit('patch', 'description', $event)" />
    </KField>
    <KField v-if="looksShown" :label="t('looks.pick')" class="sm:col-span-2">
      <button type="button" class="h-9 pl-1.5 pr-3 rounded-lg inline-flex items-center gap-2 border border-solid border-warm-200 dark:border-warm-700 bg-transparent kt-text-body text-warm-700 dark:text-warm-200 hover:bg-warm-200/60 dark:hover:bg-warm-800" :title="t('looks.change')" data-test="creature-look" @click="choosing = true">
        <LookFace chosen :id="look?.id" :size="26"
          ><span class="w-6 flex justify-center text-warm-500"><span class="i-carbon-shuffle" /></span
        ></LookFace>
        <span>{{ look ? lookName(look, locale) : config.look || t("looks.random") }}</span>
      </button>
      <LookDialog v-if="choosing" random :look="look?.id || ''" :name="config.name || ''" @pick="pick" @close="choosing = false" />
    </KField>
  </section>
</template>

<script setup>
import { computed, ref } from "vue"

import LookFace from "@/features/looks/figure/LookFace.vue"
import { lookName, lookOf } from "@/features/looks/store/catalog"
import { looksShown } from "@/features/looks/store/shown"
import KField from "@/features/studio/common/KField.vue"
import KInput from "@/features/studio/common/KInput.vue"
import { useI18n } from "@/platform/i18n/i18n"
import { useLocaleStore } from "@/platform/i18n/locale"
import { lazyView } from "@/platform/pageVersion/lazyView"

import ModelField from "./ModelField.vue"

const LookDialog = lazyView(() => import("@/features/looks/choose/LookDialog.vue"), { prefetch: false, quiet: true })

/** Who the creature is: its name, its model, what it is for and the look it starts with. */
const { t } = useI18n()
const locale = computed(() => useLocaleStore().locale)

const props = defineProps({
  config: { type: Object, default: () => ({}) },
  /** Without the name and the model, which stand elsewhere on the page. */
  plain: Boolean,
})
const emit = defineEmits(["patch"])

const look = computed(() => lookOf(String(props.config.look || "").toLowerCase()))
const choosing = ref(false)
function pick(id) {
  choosing.value = false
  emit("patch", "look", id || undefined)
}
</script>
