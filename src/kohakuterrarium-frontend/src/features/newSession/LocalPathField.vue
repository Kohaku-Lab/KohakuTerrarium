<template>
  <div class="flex flex-col gap-1">
    <span class="kt-text-body font-medium text-warm-600 dark:text-warm-300">{{ label }}</span>
    <div class="flex flex-wrap items-center gap-2">
      <div class="relative flex-1 basis-36 min-w-0">
        <input ref="inputEl" :value="modelValue" :title="modelValue" class="kt-v2-edge kt-v2-panel h-8 w-full px-3 rounded-lg border font-mono kt-text-body text-warm-800 dark:text-warm-100 placeholder:text-warm-500 focus:outline-none focus:border-iolite" :class="projects?.length ? 'pr-7' : ''" :placeholder="placeholder" spellcheck="false" :data-test="`${testId}-input`" :role="projects ? 'combobox' : undefined" :aria-label="label" :aria-autocomplete="projects ? 'list' : undefined" :aria-expanded="projects ? panelVisible : undefined" :aria-controls="panelVisible ? listId : undefined" :aria-activedescendant="activeIndex >= 0 ? optionId(activeIndex) : undefined" @input="onInput" @change="$emit('picked', $event.target.value.trim())" @focus="openProjects" @click="openProjects" @blur="onBlur" @keydown="onKeydown" />
        <button v-if="projects?.length" type="button" class="absolute right-1 top-1/2 -translate-y-1/2 h-6 w-6 flex items-center justify-center rounded text-warm-500 hover:bg-iolite/10 hover:text-warm-700 dark:hover:text-warm-200" :aria-expanded="panelVisible" :aria-controls="panelVisible ? listId : undefined" :aria-label="projectListLabel" :title="projectListLabel" :data-test="`${testId}-projects-toggle`" tabindex="-1" @mousedown.prevent @click="toggleProjects"><span :class="panelVisible ? 'i-carbon-chevron-up' : 'i-carbon-chevron-down'" /></button>
      </div>
      <button type="button" class="kt-v2-edge kt-v2-panel h-8 px-3 rounded-lg border kt-text-body text-warm-700 dark:text-warm-200 hover:border-iolite/50 flex items-center gap-1.5" :aria-label="`${browseLabel}: ${label}`" :data-test="`${testId}-browse`" @click="openBrowser"><span class="i-carbon-folder" />{{ browseLabel }}</button>
    </div>
    <div v-if="projectsOpen && listItems.length" class="kt-v2-edge kt-v2-panel max-h-36 overflow-y-auto rounded-lg border p-1">
      <ul :id="listId" role="listbox" :aria-label="label" class="m-0 p-0 list-none">
        <li v-for="(project, index) in listItems" :id="optionId(index)" :key="project.id" role="option" :aria-selected="activeIndex < 0 ? project.path === modelValue : index === activeIndex" class="flex items-center gap-2 rounded px-2 py-1 kt-text-caption cursor-pointer hover:bg-iolite/10" :class="{ 'bg-iolite/15': index === activeIndex }" @mousedown.prevent @click="onPick(project.path)">
          <span class="max-w-[50%] shrink-0 truncate" :title="project.name">{{ project.name }}</span>
          <PathText class="text-warm-500" :path="project.path" />
        </li>
      </ul>
    </div>
    <DirectoryPickerDialog v-model="pickerOpen" :initial-path="modelValue" :on-node="onNode" @pick="onPick" />
  </div>
</template>

<script setup>
import { computed, onMounted, ref, useId, watch } from "vue"

import PathText from "@/design/PathText.vue"
import DirectoryPickerDialog from "@/design/dialog/DirectoryPickerDialog.vue"

/**
 * An editable folder path of the machine `onNode` with a browser and optional project choices.
 * `picked` fires when a path is chosen or a typed one is committed.
 */
const props = defineProps({
  modelValue: { type: String, default: "" },
  label: { type: String, required: true },
  placeholder: { type: String, default: "" },
  browseLabel: { type: String, required: true },
  testId: { type: String, default: "add-path" },
  onNode: { type: String, default: "" },
  projects: { type: Array, default: undefined },
  projectListLabel: { type: String, default: "" },
})
const emit = defineEmits(["update:modelValue", "picked"])

const inputEl = ref(null)
/** The path as it was last typed or picked here. */
let own = props.modelValue

/** Scrolls a field nobody writes in to the end of its path. */
function showEnd() {
  const field = inputEl.value
  if (field && document.activeElement !== field) field.scrollLeft = field.scrollWidth
}
onMounted(showEnd)

/** A path that comes from elsewhere while the field is in use is selected: what is typed or pasted next replaces it. */
watch(
  () => props.modelValue,
  (path) => {
    if (path !== own && document.activeElement === inputEl.value) inputEl.value.select()
    own = path
  },
  { flush: "post" },
)
watch([() => props.modelValue, () => props.projects?.length], showEnd, { flush: "post" })

const pickerOpen = ref(false)
const projectsOpen = ref(false)
const activeIndex = ref(-1)
const listId = `path-projects-${useId()}`
const optionId = (index) => `${listId}-${index}`

const matches = computed(() => {
  const projects = props.projects ?? []
  if (!projects.length) return projects
  const query = props.modelValue
  if (!query || projects.some((project) => project.path === query)) return projects
  let match
  try {
    const regex = new RegExp(query, "i")
    match = (value) => regex.test(value)
  } catch {
    const literal = query.toLowerCase()
    match = (value) => value.toLowerCase().includes(literal)
  }
  return projects.filter(({ name, path }) => match(name) || match(path))
})

const showAll = ref(false)
const listItems = computed(() => (showAll.value ? (props.projects ?? []) : matches.value))
const panelVisible = computed(() => projectsOpen.value && listItems.value.length > 0)

watch([matches, listItems], () => (activeIndex.value = -1))
watch(
  activeIndex,
  (index) => {
    if (index >= 0) document.getElementById(optionId(index))?.scrollIntoView?.({ block: "nearest" })
  },
  { flush: "post" },
)

function openProjects() {
  if (props.projects) projectsOpen.value = true
}

function closeProjects() {
  projectsOpen.value = false
  activeIndex.value = -1
  showAll.value = false
}

function onBlur() {
  closeProjects()
  requestAnimationFrame(showEnd)
}

function toggleProjects() {
  if (panelVisible.value) {
    closeProjects()
  } else {
    showAll.value = true
    projectsOpen.value = true
    inputEl.value?.focus()
  }
}

function onInput(event) {
  own = event.target.value
  emit("update:modelValue", own)
  showAll.value = false
  openProjects()
}

function onKeydown(event) {
  if (!props.projects || event.isComposing) return
  const { key } = event
  if (key === "ArrowDown" || key === "ArrowUp") {
    event.preventDefault()
    openProjects()
    const count = listItems.value.length
    if (!count) return
    const index = activeIndex.value
    activeIndex.value = key === "ArrowDown" ? (index + 1) % count : index <= 0 ? count - 1 : index - 1
  } else if (projectsOpen.value && key === "Enter" && listItems.value[activeIndex.value]) {
    event.preventDefault()
    onPick(listItems.value[activeIndex.value].path)
  } else if (projectsOpen.value && key === "Escape") {
    event.preventDefault()
    event.stopPropagation()
    closeProjects()
  }
}

function openBrowser() {
  closeProjects()
  pickerOpen.value = true
}

function onPick(path) {
  closeProjects()
  own = path
  emit("update:modelValue", path)
  emit("picked", path)
}
</script>
