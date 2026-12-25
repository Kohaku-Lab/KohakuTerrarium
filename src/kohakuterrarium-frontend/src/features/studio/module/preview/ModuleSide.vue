<template>
  <div class="h-full overflow-auto px-4 py-4 flex flex-col gap-5">
    <section v-if="$slots.default" class="flex flex-col gap-2">
      <h3 :class="H3">{{ t("studioApp.try.title") }}</h3>
      <slot />
    </section>

    <section class="flex flex-col gap-2">
      <h3 :class="H3">{{ t("studio.module.preview.usedInTitle") }}</h3>
      <!-- The name in the form is not the one its creatures load. -->
      <div v-if="renameWarning" class="rounded border border-amber/30 bg-amber/10 text-amber-shadow dark:text-amber px-2 py-1.5 kt-text-caption flex items-start gap-1.5" role="status">
        <div class="i-carbon-warning-alt kt-text-body shrink-0 mt-0.5" />
        <div>
          <div class="font-medium">{{ t("studio.module.preview.renameTitle") }}</div>
          <div class="mt-0.5 opacity-90">{{ t("studio.module.preview.renameHint", { old: name, count: usedCount }) }}</div>
        </div>
      </div>
      <ModuleWiringPanel :kind="kind" :name="name" :refresh-key="refreshKey" @open="$emit('open-creature', $event)" @count-change="usedCount = $event" />
    </section>

    <section v-if="schemaError || schemaParams.length" class="flex flex-col gap-2">
      <h3 :class="H3">{{ t("studio.module.preview.schemaTitle") }}</h3>
      <div v-if="schemaError" class="kt-text-caption text-coral">{{ schemaError }}</div>
      <div v-else class="flex flex-col gap-4 opacity-90" inert>
        <OptionField v-for="one in fromParams(schemaParams)" :key="one.key" :spec="one" />
      </div>
    </section>
  </div>
</template>

<script setup>
import { computed, ref, watch } from "vue"

import OptionField from "@/features/studio/common/options/OptionField.vue"
import { fromParams } from "@/features/studio/common/options/optionSpecs"
import ModuleWiringPanel from "@/features/studio/module/preview/ModuleWiringPanel.vue"
import { schemaAPI } from "@/features/studio/store/api"
import { useI18n } from "@/platform/i18n/i18n"

/** Beside the editor of a module: a try of it (the slot), the creatures that use it, and the options they can set. */
const props = defineProps({
  kind: { type: String, required: true },
  name: { type: String, required: true },
  /** The file of the module, as the workspace names it. */
  path: { type: String, default: "" },
  /** The name typed in the form; another one than `name` breaks what loads it. */
  currentIdentity: { type: String, default: "" },
  /** Changes after every save, to read options and users again. */
  refreshKey: { type: Number, default: 0 },
})
defineEmits(["open-creature"])

const H3 = "kt-text-body font-semibold text-warm-800 dark:text-warm-100"

const { t } = useI18n()
const schemaParams = ref([])
const schemaError = ref("")
const usedCount = ref(0)

const renameWarning = computed(() => !!props.currentIdentity && props.currentIdentity !== props.name && usedCount.value > 0)

let request = 0
async function refreshSchema() {
  const id = ++request
  let params = []
  let error = ""
  try {
    const res = await schemaAPI.moduleSchema({ kind: props.kind, name: props.name, type: "custom", module: props.path, class_name: null })
    params = res?.params || []
  } catch (e) {
    error = e?.message || String(e)
  }
  if (id !== request) return
  schemaParams.value = params
  schemaError.value = error
}

watch(() => [props.kind, props.name, props.path, props.refreshKey], refreshSchema, { immediate: true })
</script>
