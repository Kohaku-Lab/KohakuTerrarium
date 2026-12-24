<template>
  <div class="flex flex-col gap-2">
    <div v-if="!params.length" class="kt-text-caption text-warm-500 italic px-1">
      {{ t("studio.module.params.empty") }}
    </div>
    <div v-for="(p, i) in params" :key="i" class="kt-v2-card flex flex-col gap-1 px-2 py-2">
      <div class="flex items-center gap-2">
        <KInput :model-value="p.name" class="flex-1" placeholder="param_name" @update:model-value="update(i, 'name', $event)" />
        <KSelect :model-value="p.type_hint || types[0].value" :options="types" @update:model-value="update(i, 'type_hint', $event)" />
        <KCheckbox :model-value="!!p.required" :label="t('studio.module.params.required')" @update:model-value="update(i, 'required', $event)" />
        <button class="w-7 h-7 inline-flex items-center justify-center rounded text-warm-500 hover:text-coral hover:bg-coral/10" :title="t('studio.module.params.remove')" @click="remove(i)">
          <div class="i-carbon-trash-can kt-text-body" />
        </button>
      </div>
      <div class="flex items-center gap-2">
        <KInput :model-value="defaultAsString(p.default)" class="flex-1" :placeholder="t('studio.module.params.defaultPlaceholder')" :disabled="p.required" @update:model-value="updateDefault(i, $event)" />
        <div class="flex items-center gap-0.5">
          <button class="w-6 h-6 inline-flex items-center justify-center rounded text-warm-500 hover:bg-warm-200 dark:hover:bg-warm-800 disabled:opacity-30 disabled:cursor-not-allowed" :disabled="i === 0" :title="t('studio.module.params.moveUp')" @click="move(i, -1)">
            <div class="i-carbon-chevron-up kt-text-caption" />
          </button>
          <button class="w-6 h-6 inline-flex items-center justify-center rounded text-warm-500 hover:bg-warm-200 dark:hover:bg-warm-800 disabled:opacity-30 disabled:cursor-not-allowed" :disabled="i === params.length - 1" :title="t('studio.module.params.moveDown')" @click="move(i, 1)">
            <div class="i-carbon-chevron-down kt-text-caption" />
          </button>
        </div>
      </div>
      <input :value="p.description || ''" class="w-full px-2 py-1 rounded kt-text-body bg-transparent border-0 focus:outline-none text-warm-600 dark:text-warm-400 focus:bg-warm-100/60 dark:focus:bg-warm-900/60" :placeholder="t('studio.module.params.descriptionPlaceholder')" @input="update(i, 'description', $event.target.value)" />
    </div>
    <button class="self-start inline-flex items-center gap-1 kt-text-body text-iolite hover:underline px-1 py-1" @click="add">
      <div class="i-carbon-add kt-text-body" />
      {{ t("studio.module.params.add") }}
    </button>
  </div>
</template>

<script>
const TYPE_HINT_OPTIONS = ["str", "int", "float", "bool", "list[str]", "dict", "Any"].map((v) => ({ value: v, label: v }))
</script>

<script setup>
import KCheckbox from "@/features/studio/common/KCheckbox.vue"
import KInput from "@/features/studio/common/KInput.vue"
import KSelect from "@/features/studio/common/KSelect.vue"
import { useI18n } from "@/platform/i18n/i18n"

const { t } = useI18n()

const props = defineProps({
  /** Array of { name, type_hint, default, required, description }. */
  params: { type: Array, default: () => [] },
  /** The type choices, [{value, label}]; Python hints unless the caller passes others (JSON types for tool arguments). */
  types: { type: Array, default: () => TYPE_HINT_OPTIONS },
})

const emit = defineEmits(["update:params"])

function emitReplace(next) {
  emit("update:params", next)
}

function add() {
  emitReplace([...props.params, { name: "", type_hint: props.types[0].value, default: null, required: false, description: "" }])
}

function remove(idx) {
  emitReplace(props.params.filter((_, i) => i !== idx))
}

function move(idx, delta) {
  const next = [...props.params]
  const target = idx + delta
  if (target < 0 || target >= next.length) return
  const [x] = next.splice(idx, 1)
  next.splice(target, 0, x)
  emitReplace(next)
}

function update(idx, key, value) {
  const next = props.params.map((p, i) => (i === idx ? { ...p, [key]: value } : p))
  // Clearing required means an empty default should become null, not undefined.
  if (key === "required" && value === true) next[idx].default = null
  emitReplace(next)
}

function updateDefault(idx, raw) {
  const p = props.params[idx]
  const hint = (p.type_hint || "").toLowerCase()
  let parsed
  if (raw === "" || raw == null) {
    parsed = null
  } else if (hint.includes("bool")) {
    parsed = raw.toLowerCase() === "true"
  } else if (hint === "int" || hint.includes("int")) {
    const n = Number(raw)
    parsed = Number.isFinite(n) ? Math.trunc(n) : raw
  } else if (hint === "float" || hint.includes("float")) {
    const n = Number(raw)
    parsed = Number.isFinite(n) ? n : raw
  } else if (hint.startsWith("list") || hint === "dict" || hint === "any") {
    // Let the author write JSON-ish literals; keep as string otherwise.
    try {
      parsed = JSON.parse(raw)
    } catch {
      parsed = raw
    }
  } else {
    parsed = raw
  }
  update(idx, "default", parsed)
}

function defaultAsString(value) {
  if (value == null) return ""
  if (typeof value === "object") {
    try {
      return JSON.stringify(value)
    } catch {
      return ""
    }
  }
  return String(value)
}
</script>
