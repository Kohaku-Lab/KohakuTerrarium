<template>
  <div v-if="items.length" class="flex flex-col gap-1.5 min-w-0" data-test="question-shown">
    <div v-for="item in items" :key="item.key" class="min-w-0">
      <button v-if="pictured(item)" type="button" class="kt-shown-picture kt-v2-line" :title="shownName(item)" :data-test="`question-show-${item.key}`" @click="$emit('open', item)"><img :src="item.url" :alt="shownName(item)" loading="lazy" @error="broken = [...broken, item.key]" /></button>
      <component :is="item.kind === 'link' ? 'a' : 'button'" v-else :type="item.kind === 'link' ? undefined : 'button'" :href="item.kind === 'link' ? item.url : undefined" :target="item.kind === 'link' ? '_blank' : undefined" rel="noopener noreferrer" class="kt-shown-row kt-v2-line" :data-test="`question-show-${item.key}`" @click="item.kind === 'link' || $emit('open', item)">
        <span class="shrink-0 text-warm-500" :class="shownIcon(item)" />
        <span class="min-w-0 truncate" :class="item.kind === 'file' ? 'font-mono' : 'flex-1'" :title="shownName(item)">{{ item.path ? baseName(item.name) : shownName(item) }}</span>
        <span v-if="item.kind === 'file'" class="kt-shown-folder truncate kt-text-caption text-warm-500" :title="item.name">{{ item.path ? folderOf(item.name) : "" }}</span>
        <span v-if="item.kind === 'pearl'" class="shrink-0 kt-text-caption text-warm-500">{{ t("pearl.version", { n: item.number }) }}</span>
        <span class="shrink-0 text-warm-400" :class="item.kind === 'link' ? 'i-carbon-launch' : 'i-carbon-chevron-right'" />
      </component>
    </div>
  </div>
</template>

<script setup>
import { ref } from "vue"

import { shownIcon, shownKind, shownName } from "@/features/questions/model"
import { baseName } from "@/features/session/model/workspace/languageOf"
import { pathEnd } from "@/features/shell/waiting/approval"
import { useI18n } from "@/platform/i18n/i18n"

/** What a question gives to look at, a row each, pictures as pictures; emits `open(item)`. */
defineProps({ items: { type: Array, required: true } })
defineEmits(["open"])

const { t } = useI18n()
const broken = ref([])
const pictured = (item) => shownKind(item) === "image" && item.url && !broken.value.includes(item.key)
const folderOf = (path) => pathEnd(path.slice(0, -baseName(path).length).replace(/[\\/]$/, ""), 28)
</script>

<style scoped>
.kt-shown-row {
  display: flex;
  align-items: center;
  gap: 0.5rem;
  width: 100%;
  min-height: 2.25rem;
  padding: 0.25rem 0.625rem;
  border-width: 1px;
  border-style: solid;
  border-radius: 0.5rem;
  background: transparent;
  color: inherit;
  font-size: var(--kt-fs-body);
  text-align: left;
  text-decoration: none;
  cursor: pointer;
}
.kt-shown-row:hover,
.kt-shown-picture:hover {
  border-color: var(--kg-edge-iolite);
}
.kt-shown-folder {
  flex: 1 100 0;
  min-width: 0;
}
.kt-shown-picture {
  display: block;
  max-width: 100%;
  padding: 0;
  overflow: hidden;
  border-width: 1px;
  border-style: solid;
  border-radius: 0.5rem;
  background: transparent;
  cursor: zoom-in;
}
.kt-shown-picture img {
  display: block;
  max-width: 100%;
  max-height: 16rem;
  object-fit: contain;
}
</style>
