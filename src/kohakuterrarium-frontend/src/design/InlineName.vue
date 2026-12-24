<template>
  <span ref="el" @click="onClick" @dblclick.stop="begin" @dragstart="blockDrag">
    <input v-if="editing" ref="input" v-model="draft" class="w-full min-w-0 rounded border border-iolite bg-warm-50 dark:bg-warm-900 text-inherit px-1 outline-none" :aria-label="value" :disabled="saving" data-keeps-escape data-test="inline-name-input" @click.stop @dblclick.stop @contextmenu.stop @keydown.stop="onKey" @keyup.stop.prevent @keypress.stop @blur="save" />
    <template v-else>{{ display }}</template>
  </span>
</template>

<script setup>
import { nextTick, onBeforeUnmount, onMounted, ref, watch } from "vue"
import { ElMessage } from "element-plus"

const props = defineProps({
  value: { type: String, default: "" },
  disabled: Boolean,
  deferClick: Boolean,
  rename: { type: Function, required: true },
})
const emit = defineEmits(["editing", "activate"])
let clickTimer
let initialValue
const el = ref(null)
/** What has the focus for this name: F2 there starts the change, and it gets the focus back. */
let host = null
function onHostKey(event) {
  if (event.key !== "F2" || props.disabled) return
  event.preventDefault()
  void begin()
}
onMounted(() => {
  host = el.value.closest("button, a, [tabindex]")
  host?.addEventListener("keydown", onHostKey)
})
onBeforeUnmount(() => {
  clearTimeout(clickTimer)
  host?.removeEventListener("keydown", onHostKey)
})
function onClick(event) {
  if (!props.deferClick) return
  event.stopPropagation()
  clearTimeout(clickTimer)
  if (!editing.value && event.detail < 2) clickTimer = setTimeout(() => emit("activate"), 100)
}
const input = ref(null)
const editing = ref(false)
const saving = ref(false)
const draft = ref("")
const display = ref(props.value)
watch(
  () => props.value,
  (value) => {
    if (!editing.value && !saving.value) display.value = value
  },
)

async function begin() {
  if (props.disabled || editing.value || saving.value) return
  clearTimeout(clickTimer)
  initialValue = props.value
  draft.value = display.value
  editing.value = true
  emit("editing", true)
  await nextTick()
  input.value?.focus()
  input.value?.select()
}
function close() {
  if (props.value !== initialValue) display.value = props.value
  editing.value = false
  emit("editing", false)
}
function onKey(event) {
  if (event.isComposing || event.keyCode === 229) return
  if (event.key === "Escape") {
    event.preventDefault()
    close()
    host?.focus()
  } else if (event.key === "Enter") {
    event.preventDefault()
    void save()
    host?.focus()
  }
}
function blockDrag(event) {
  if (editing.value) {
    event.preventDefault()
    event.stopPropagation()
  }
}
async function save() {
  if (!editing.value || saving.value) return
  const text = draft.value.trim()
  const previous = display.value
  if (!text || text === previous) {
    close()
    return
  }
  draft.value = text
  saving.value = true
  close()
  display.value = text
  try {
    if ((await props.rename(text)) === false) display.value = props.value !== initialValue ? props.value : previous
    else if (props.value !== initialValue) display.value = props.value
  } catch (error) {
    display.value = props.value !== initialValue ? props.value : previous
    ElMessage.error(error?.response?.data?.detail || error?.message || String(error))
  } finally {
    saving.value = false
  }
}
defineExpose({ begin })
</script>
