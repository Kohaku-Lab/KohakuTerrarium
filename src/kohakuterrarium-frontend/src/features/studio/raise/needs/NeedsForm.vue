<template>
  <form class="flex flex-col gap-2" data-test="needs-form" @submit.prevent="save">
    <label v-for="need in needs" :key="need.name" class="flex items-center gap-x-3 gap-y-1 flex-wrap">
      <span class="w-56 max-w-full shrink-0 font-mono kt-text-caption text-warm-700 dark:text-warm-200 [overflow-wrap:anywhere]">{{ need.name }}</span>
      <span class="flex-1 min-w-40"><KInput v-model="values[need.name]" :type="need.secret ? 'password' : 'text'" autocomplete="off" spellcheck="false" :disabled="saving" :data-test="`needs-field-${need.name}`" /></span>
    </label>
    <div class="flex items-center gap-2 flex-wrap">
      <p class="flex-1 min-w-40 kt-text-caption" :class="error ? 'text-coral' : 'text-warm-500'" :role="error ? 'alert' : undefined">{{ error || t("raise.needs.kept") }}</p>
      <slot />
      <KButton type="submit" size="sm" variant="primary" :disabled="saving || !filled" data-test="needs-save">{{ t(saving ? "studio.frame.saving" : "studio.frame.save") }}</KButton>
    </div>
  </form>
</template>

<script setup>
import { computed, reactive, ref } from "vue"

import KButton from "@/features/studio/common/KButton.vue"
import KInput from "@/features/studio/common/KInput.vue"
import { useI18n } from "@/platform/i18n/i18n"

/** Fields for what a creature needs from the user. `give(values)` keeps those that were filled in. */
const props = defineProps({
  /** `[{name, secret}]` */
  needs: { type: Array, required: true },
  give: { type: Function, required: true },
})
const emit = defineEmits(["given"])

const { t } = useI18n()
const values = reactive({})
const saving = ref(false)
const error = ref("")

const said = computed(() => props.needs.filter(({ name }) => values[name]?.trim()))
const filled = computed(() => said.value.length > 0)

async function save() {
  if (saving.value || !filled.value) return
  saving.value = true
  error.value = ""
  try {
    const names = said.value.map(({ name }) => name)
    await props.give(Object.fromEntries(names.map((name) => [name, values[name]])))
    for (const name of names) delete values[name]
    emit("given")
  } catch (err) {
    error.value = err?.message || String(err)
  } finally {
    saving.value = false
  }
}
</script>
