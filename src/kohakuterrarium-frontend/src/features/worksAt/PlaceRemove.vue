<template>
  <ModalShell :title="t('worksAt.remove.title', { name: signsShown(place.name) })" @close="$emit('close')">
    <div class="flex flex-col gap-2" data-test="place-remove">
      <p v-if="there.length" class="m-0 kt-text-body text-warm-700 dark:text-warm-200 break-words" data-test="place-remove-who">{{ t("worksAt.remove.who", { names: signsShown(there.join(", ")) }) }}</p>
      <button type="button" :class="ROW" :disabled="!!busy" data-test="place-remove-clean" @click="remove(true)">
        <span :class="busy === 'clean' ? 'i-carbon-circle-dash animate-spin' : 'i-carbon-clean'" class="mt-0.5 shrink-0" />
        <span class="min-w-0"
          ><span class="block kt-text-body font-medium text-warm-800 dark:text-warm-100">{{ t(own ? "worksAt.remove.container" : "worksAt.remove.clean") }}</span
          ><span class="block kt-text-caption text-warm-500">{{ t(own ? "worksAt.remove.container.hint" : "worksAt.remove.clean.hint") }}</span></span
        >
      </button>
      <button type="button" :class="ROW" :disabled="!!busy" data-test="place-remove-only" @click="remove(false)">
        <span :class="busy === 'only' ? 'i-carbon-circle-dash animate-spin' : 'i-carbon-subtract'" class="mt-0.5 shrink-0" />
        <span class="min-w-0"
          ><span class="block kt-text-body font-medium text-warm-800 dark:text-warm-100">{{ t("worksAt.remove.only") }}</span
          ><span class="block kt-text-caption text-warm-500">{{ t("worksAt.remove.only.hint") }}</span></span
        >
      </button>
      <p v-if="error" class="m-0 kt-text-caption text-coral" role="alert">{{ error }}</p>
    </div>
  </ModalShell>
</template>

<script setup>
import { computed, onMounted, ref } from "vue"

import { signsShown } from "@/design/format/signs"
import ModalShell from "@/design/ModalShell.vue"
import { refusalText } from "@/features/worksAt/reasons"
import { useI18n } from "@/platform/i18n/i18n"
import { usePlacesStore } from "@/state/places/places"
import { placesAPI } from "@/state/places/placesApi"

/** Two ways to be done with a place: with what KT put there, or off the list only. */
const props = defineProps({ place: { type: Object, required: true } })
const emit = defineEmits(["close", "removed"])

const ROW = "kt-v2-edge kt-v2-panel w-full px-3 py-2.5 flex items-start gap-2.5 text-left rounded-lg border text-warm-600 dark:text-warm-300 hover:border-iolite/50 disabled:opacity-60"

const { t } = useI18n()
const places = usePlacesStore()
const own = computed(() => !!props.place.saved.made_here)
const busy = ref("")
const error = ref("")
/** The names of the creatures that work there now. */
const there = ref([])

onMounted(async () => {
  try {
    there.value = await placesAPI.whoWorksAt(props.place.name)
  } catch {
    /* an older server cannot tell; the choice stands without it */
  }
})

async function remove(clean) {
  busy.value = clean ? "clean" : "only"
  error.value = ""
  try {
    await places.remove(props.place.name, { clean })
    emit("removed")
    emit("close")
  } catch (err) {
    error.value = refusalText(err, t)
  } finally {
    busy.value = ""
  }
}
</script>
