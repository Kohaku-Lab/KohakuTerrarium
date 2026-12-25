<template>
  <section v-if="dialog" class="kt-v2-float kt-v2-edge absolute top-4 left-1/2 -translate-x-1/2 w-90 max-w-[92%] rounded-xl border shadow-lg p-3 kt-text-body text-warm-800 dark:text-warm-100" role="alertdialog" :aria-label="t('side.screen.page.says')" data-test="page-dialog">
    <p class="m-0 kt-text-caption text-warm-500">{{ t("side.screen.page.says") }}</p>
    <p class="m-0 mt-1 max-h-40 overflow-y-auto whitespace-pre-wrap break-words">{{ dialog.kind === "beforeunload" ? t("side.screen.page.leave") : dialog.message }}</p>
    <form class="mt-2.5 flex flex-wrap items-center justify-end gap-2" @submit.prevent="answer(true)">
      <input v-if="dialog.kind === 'prompt'" v-model="text" type="text" autocomplete="off" class="w-full h-8 px-2.5 rounded-md border kt-v2-edge kt-v2-panel outline-none focus:border-iolite/60" :aria-label="dialog.message" :readonly="!usable" data-test="page-answer" />
      <KButton v-if="dialog.kind !== 'alert'" size="sm" :disabled="!usable" data-action="page-cancel" @click="answer(false)">{{ t("side.screen.page.cancel") }}</KButton>
      <KButton size="sm" type="submit" variant="primary" :disabled="!usable" data-action="page-ok">{{ t("side.screen.page.ok") }}</KButton>
    </form>
  </section>
  <section v-else-if="files" class="kt-v2-float kt-v2-edge absolute top-4 left-1/2 -translate-x-1/2 w-90 max-w-[92%] rounded-xl border shadow-lg p-3 kt-text-body text-warm-800 dark:text-warm-100" role="dialog" :aria-label="t('side.screen.page.says')" data-test="page-files">
    <p class="m-0 kt-text-caption text-warm-500">{{ t("side.screen.page.says") }}</p>
    <p class="m-0 mt-1 break-words" :role="handing ? 'status' : undefined">{{ handing ? t("side.screen.page.sending", handing) : t(files.multiple ? "side.screen.page.wantsFiles" : "side.screen.page.wantsFile") }}</p>
    <div v-if="!handing" class="mt-2.5 flex items-center justify-end gap-2">
      <input ref="filesEl" type="file" class="hidden" :multiple="files.multiple" data-test="page-file" @change="picked" />
      <KButton size="sm" :disabled="!usable" data-action="no-files" @click="emit('step', { do: 'files', sizes: [] })">{{ t("side.screen.page.cancel") }}</KButton>
      <KButton size="sm" variant="primary" :disabled="!usable" data-action="choose-files" @click="filesEl.click()">{{ t("side.screen.page.pick") }}</KButton>
    </div>
  </section>
  <section v-else-if="usable && field?.kind === 'select'" class="kt-v2-float kt-v2-edge absolute top-4 left-1/2 -translate-x-1/2 min-w-56 max-w-[92%] max-h-[80%] flex flex-col rounded-xl border shadow-lg p-1 kt-text-body" data-test="page-choices">
    <p class="m-0 px-2.5 py-1.5 kt-text-caption text-warm-500">{{ t("side.screen.page.choose") }}</p>
    <div class="min-h-0 overflow-y-auto" :aria-label="t('side.screen.page.choose')" role="listbox">
      <button v-for="(choice, index) in field.choices" :key="index" type="button" role="option" class="w-full min-h-8 max-md:min-h-11 flex items-center gap-2 px-2.5 py-1 rounded-lg text-left text-warm-800 dark:text-warm-100 hover:bg-warm-200/60 dark:hover:bg-warm-800/60" :aria-selected="index === field.index" data-test="page-choice" @click="emit('step', { do: 'choose', index })">
        <span class="i-carbon-checkmark shrink-0" :class="index === field.index ? 'text-iolite dark:text-iolite-light' : 'opacity-0'" /><span class="min-w-0 truncate">{{ choice }}</span>
      </button>
    </div>
  </section>
</template>

<script setup>
import { ref, watch } from "vue"

import KButton from "@/design/ActionButton.vue"
import { useV2T } from "@/features/session/model/v2Strings"

/**
 * What a page asks that its picture does not show: its dialog, files from the user's device, or the
 * choices of the list that was opened. `handing` is what is being sent of the files: `{ name, percent }`.
 */
const props = defineProps({
  dialog: { type: Object, default: null },
  field: { type: Object, default: null },
  files: { type: Object, default: null },
  handing: { type: Object, default: null },
  usable: { type: Boolean, default: false },
})
const emit = defineEmits(["step", "hand"])

const t = useV2T()
const text = ref("")
const filesEl = ref(null)

function picked(event) {
  const chosen = [...event.target.files]
  if (chosen.length) emit("hand", chosen)
}

function answer(accept) {
  const more = accept && props.dialog.kind === "prompt" ? { text: text.value } : {}
  emit("step", { do: "answer", accept, ...more })
}

watch(
  () => props.dialog?.message,
  () => (text.value = props.dialog?.default || ""),
  { immediate: true },
)
</script>
