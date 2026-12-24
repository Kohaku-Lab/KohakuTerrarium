<template>
  <div class="flex flex-col gap-4">
    <label class="flex flex-col gap-1.5">
      <span :class="LABEL">{{ t("gems.setup.purpose") }}</span>
      <el-input v-model="draft.purpose" type="textarea" :autosize="{ minRows: 2, maxRows: 8 }" data-test="gem-purpose" />
    </label>
    <div class="flex flex-col gap-1.5">
      <button type="button" class="kt-tap-around self-start max-w-full flex items-center gap-1.5 text-left" :aria-expanded="open" data-test="gem-attention" @click="open = !open">
        <span class="shrink-0 text-warm-500" :class="open ? 'i-carbon-chevron-down' : 'i-carbon-chevron-right'" />
        <span class="shrink-0" :class="LABEL">{{ t("gems.setup.attention") }}</span>
        <span class="truncate" :class="HINT">{{ picked || t("gems.setup.attentionNone") }}</span>
      </button>
      <span v-if="open" :class="HINT">{{ t("gems.setup.attentionHint") }}</span>
      <ul v-if="open" class="kt-v2-card m-0 p-0 list-none overflow-hidden">
        <li v-for="place in places" :key="place.path" class="kt-v2-line border-b">
          <label class="min-h-10 max-md:min-h-12 px-3 py-1.5 flex items-center gap-2.5 cursor-pointer hover:bg-warm-100/60 dark:hover:bg-warm-800/40">
            <input type="checkbox" class="accent-iolite dark:[color-scheme:dark] w-4 h-4 shrink-0" :checked="draft.looks_after.includes(place.path)" :data-test="`gem-place-${place.name}`" @change="toggle(place.path)" />
            <span class="shrink-0 kt-text-body text-warm-800 dark:text-warm-100">{{ place.name }}</span>
            <PathText class="flex-1 !text-right font-mono kt-text-caption text-warm-500" :path="place.path" />
          </label>
        </li>
        <li>
          <button type="button" class="w-full min-h-10 max-md:min-h-12 px-3 flex items-center gap-2.5 kt-text-body text-iolite hover:bg-warm-100/60 dark:hover:bg-warm-800/40" data-test="gem-add-folder" @click="picking = true"><span class="i-carbon-add w-4 shrink-0" />{{ t("gems.setup.addFolder") }}</button>
        </li>
      </ul>
    </div>
    <div class="flex flex-col gap-1.5" role="radiogroup" :aria-label="t('gems.setup.ideas')">
      <span :class="LABEL">{{ t("gems.setup.ideas") }}</span>
      <ChoiceRow v-for="way in ['branch', 'in_place']" :key="way" :picked="draft.settings.own_ideas === way" :title="ideas(way)" :data-test="`gem-ideas-${way}`" @pick="draft.settings.own_ideas = way" />
      <span :class="HINT">{{ t("gems.setup.ideasHint") }}</span>
    </div>
    <FolderSheet v-if="picking && isCompact" initial="" @close="picking = false" @back="picking = false" @pick="add" />
    <DirectoryPickerDialog v-else-if="!isCompact" v-model="picking" @pick="add" />
  </div>
</template>

<script setup>
import { computed, ref } from "vue"

import PathText from "@/design/PathText.vue"
import DirectoryPickerDialog from "@/design/folders/DirectoryPickerDialog.vue"
import { FolderSheet } from "@/features/shell/newSession/lazySheets"
import { useDensity } from "@/platform/device/useDensity"
import { nameOf } from "@/features/gems/model/diary"
import { branchOf } from "@/features/gems/model/draft"
import ChoiceRow from "@/features/gems/setup/ChoiceRow.vue"
import { HINT, LABEL } from "@/features/gems/setup/words"
import { useI18n } from "@/platform/i18n/i18n"

/** What the Gem is for: its purpose, folders to pay special attention to, and where its own ideas go. */
const props = defineProps({
  projects: { type: Array, required: true },
  // Whether a project here is in a git folder: only then is there a branch to speak of.
  git: { type: Boolean, default: false },
})
const draft = defineModel("draft", { type: Object, required: true })

const { t } = useI18n()
const { isCompact } = useDensity()
const picking = ref(false)
const open = ref(false)
const added = ref(draft.value.looks_after.filter((path) => !props.projects.some((one) => one.path === path)))

/** The branch is named after the Gem, so it shows once the Gem has a name. */
function ideas(way) {
  const branch = branchOf(draft.value.name)
  if (way === "branch" && !props.git) return t("gems.setup.ideas.beside")
  if (way !== "branch" || !branch) return t(`gems.setup.ideas.${way}`)
  return t("gems.setup.ideas.branchNamed", { branch })
}

const places = computed(() => {
  const known = new Set(props.projects.map((one) => one.path))
  const own = [...new Set([...added.value, ...draft.value.looks_after])].filter((path) => !known.has(path))
  return [...props.projects, ...own.map((path) => ({ path, name: nameOf(path) }))]
})

const picked = computed(() =>
  places.value
    .filter((place) => draft.value.looks_after.includes(place.path))
    .map((place) => place.name)
    .join(", "),
)

function toggle(path) {
  const now = draft.value.looks_after
  draft.value.looks_after = now.includes(path) ? now.filter((one) => one !== path) : [...now, path]
}

function add(path) {
  picking.value = false
  if (!path) return
  added.value.push(path)
  if (!draft.value.looks_after.includes(path)) toggle(path)
}
</script>
