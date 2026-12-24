<template>
  <section class="kt-v2-line border-b pb-3" data-test="model-current">
    <div class="px-4 pt-3 flex items-center gap-3">
      <span class="flex-1 min-w-0">
        <span class="block break-words text-[15.5px] leading-[21px] font-semibold text-iolite dark:text-iolite-light">{{ pick.name || t("touch.model.unknown") }}</span>
        <span v-if="pick.provider" class="block truncate text-[12.5px] leading-[18px] text-warm-600 dark:text-warm-400">{{ providerName(pick.provider, true, entry?.provider_title) }}</span>
      </span>
      <span :class="busy ? 'i-carbon-circle-dash animate-spin text-aquamarine' : 'i-carbon-checkmark text-iolite dark:text-iolite-light'" class="text-lg shrink-0" />
    </div>

    <div v-for="g in groups" :key="g.name" class="px-4 pt-3">
      <h4 :class="CAP">{{ g.name }}</h4>
      <div class="flex flex-wrap gap-2">
        <button v-for="o in g.options" :key="o" type="button" :class="[CHIP, pick.selections[g.name] === o ? ON : OFF]" :aria-pressed="pick.selections[g.name] === o" :disabled="busy" :data-test="`model-var-${g.name}-${o}`" @click="toggle(g.name, o)">
          <span class="truncate">{{ o }}</span>
        </button>
      </div>
    </div>

    <template v-if="entry && !clash">
      <button v-if="!editing" type="button" class="w-full min-h-11 mt-1 px-4 flex items-center gap-2 text-left text-sm text-warm-600 dark:text-warm-400 active:bg-warm-200/60 dark:active:bg-warm-800" data-test="model-context-row" @click="editing = true">
        <span class="flex-1">{{ t("touch.model.context") }}</span
        ><span class="font-mono text-[13px] text-warm-800 dark:text-warm-100">{{ formatContext(pick.context || defaultContext) || "–" }}</span
        ><span class="i-carbon-chevron-down text-warm-400" />
      </button>
      <form v-else class="px-4 pt-3" data-test="model-context" @submit.prevent="setContext">
        <h4 :class="CAP">{{ t("touch.model.context") }}</h4>
        <div class="flex gap-2">
          <input :value="draft.text.value" type="text" inputmode="decimal" enterkeyhint="done" autocomplete="off" class="kt-v2-edge kt-v2-panel flex-1 min-w-0 h-11 px-3 rounded-xl border font-mono text-base text-warm-800 dark:text-warm-100 placeholder:text-warm-500 focus:outline-none focus:border-iolite" :placeholder="t('touch.model.contextDefault')" :aria-label="t('touch.model.context')" data-test="model-context-input" @input="draft.edit($event.target.value)" />
          <button type="submit" class="h-11 px-5 shrink-0 rounded-xl bg-iolite text-white text-[15px] font-medium disabled:opacity-40" :disabled="busy || draft.invalid.value || !changed" data-test="model-context-set">{{ t("touch.model.set") }}</button>
        </div>
        <div class="flex flex-wrap gap-2 pt-2">
          <button v-for="count in draft.suggestions.value" :key="count" type="button" :class="[CHIP, draft.pinned.value && draft.value.value === count ? ON : OFF]" :disabled="busy" :data-test="`model-context-${count}`" @click="draft.pick(count)">{{ formatContext(count) }}</button>
        </div>
        <p v-if="draft.invalid.value" class="m-0 pt-2 text-[13px] text-coral-shadow dark:text-coral-light" role="alert">{{ t("touch.model.contextInvalid") }}</p>
        <p v-else-if="draft.exceeds.value" class="m-0 pt-2 text-[13px] text-amber-shadow dark:text-amber-light" role="status" data-test="model-context-over">{{ t("touch.model.contextOver", { size: formatContext(draft.window.value) }) }}</p>
        <p v-else class="m-0 pt-2 text-[13px] text-warm-600 dark:text-warm-400">{{ t("touch.model.contextHint") }}</p>
      </form>
    </template>
  </section>
</template>

<script setup>
import { computed, ref, watch } from "vue"

import { buildSelector, keepOffered, parseSelector, variationGroups } from "@/features/session/model/phone/modelPick"
import { providerName } from "@/features/models/inventory/providerName"
import { useContextDraft } from "@/features/models/inventory/useContextDraft"
import { contextText, formatContext, takeContext, withContext } from "@/features/models/inventory/contextLength"
import { useI18n } from "@/platform/i18n/i18n"

/**
 * The model in use, with what can be changed about it: its variations, each a
 * tap, and how much context it gets. `change` gives the new selector.
 */
const props = defineProps({
  selector: { type: String, default: "" },
  entry: { type: Object, default: null },
  live: { type: Object, default: () => ({}) },
  busy: { type: Boolean, default: false },
})
const emit = defineEmits(["change"])

const CAP = "m-0 pb-1.5 text-xs font-semibold text-warm-600 dark:text-warm-400"
const CHIP = "h-11 max-w-full px-4 rounded-full border text-sm whitespace-nowrap disabled:opacity-50"
const ON = "bg-iolite/12 border-iolite/60 text-iolite dark:text-iolite-light font-medium"
const OFF = "kt-v2-edge text-warm-700 dark:text-warm-200"

const { t } = useI18n()
const editing = ref(false)

const pick = computed(() => {
  const parsed = parseSelector(props.selector)
  return { ...parsed, ...takeContext(parsed.selections, props.entry?.variation_groups) }
})
const groups = computed(() => variationGroups(props.entry))
// A preset with a variation group named `context` keeps `context=` for that group.
const clash = computed(() => groups.value.some((g) => g.name === "context"))

const defaultContext = computed(() => (!pick.value.context && props.live.maxContext) || props.entry?.max_context || 0)
const draft = useContextDraft(defaultContext, () => props.entry?.context_window || props.live.contextWindow || null)
watch(
  () => [props.selector, props.entry],
  () => draft.start(contextText(pick.value.context)),
  { immediate: true },
)

const provider = computed(() => pick.value.provider || props.entry?.provider || props.entry?.login_provider || "")
function selectorWith(selections, context) {
  const built = buildSelector(provider.value, props.entry?.name || pick.value.name, keepOffered(props.entry, selections))
  return clash.value ? built : withContext(built, context)
}
const next = computed(() => selectorWith(pick.value.selections, draft.override.value))
const changed = computed(() => next.value !== selectorWith(pick.value.selections, pick.value.context))

function toggle(group, option) {
  const selections = { ...pick.value.selections }
  if (selections[group] === option) delete selections[group]
  else selections[group] = option
  emit("change", selectorWith(selections, pick.value.context))
}

function setContext() {
  if (props.busy || draft.invalid.value || !changed.value) return
  emit("change", next.value)
}
</script>
