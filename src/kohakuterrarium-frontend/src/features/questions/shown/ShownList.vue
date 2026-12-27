<template>
  <div v-if="items.length" class="kt-shown-list min-w-0" :class="pictures > 1 ? 'is-many' : ''" data-test="question-shown">
    <template v-for="item in items" :key="item.key">
      <figure v-if="pictured(item)" class="m-0 min-w-0" :class="isOut(item) ? 'is-out' : ''">
        <button type="button" class="kt-shown-picture kt-v2-line" :title="signsShown(shownName(item))" :data-test="`question-show-${item.key}`" @click="$emit('open', item)"><img :src="item.url" :alt="shownName(item)" loading="lazy" @error="broken = [...broken, item.key]" /></button>
        <figcaption v-if="pictures > 1" class="flex items-center gap-1 kt-text-caption text-warm-500">
          <span class="min-w-0 flex-1 truncate" :title="signsShown(shownName(item))">{{ signsShown(item.pick || baseName(shownName(item))) }}</span
          ><LeaveOut v-if="version && !item.option" :version="version" :place="shownName(item)" />
        </figcaption>
      </figure>
      <div v-else class="kt-shown-line flex items-center gap-1 min-w-0" :class="isOut(item) ? 'is-out' : ''">
        <component :is="item.kind === 'link' ? 'a' : 'button'" :type="item.kind === 'link' ? undefined : 'button'" :href="item.kind === 'link' ? item.url : undefined" :target="item.kind === 'link' ? '_blank' : undefined" rel="noopener noreferrer" class="kt-shown-row kt-v2-line" :data-test="`question-show-${item.key}`" @click="item.kind === 'link' || $emit('open', item)">
          <span class="shrink-0 text-warm-500" :class="shownIcon(item)" />
          <span class="min-w-0 truncate" :class="item.kind === 'file' ? (item.pick ? '' : 'font-mono') : 'flex-1'" :title="signsShown(shownName(item))">{{ signsShown(shownLabel(item)) }}</span>
          <span v-if="item.kind === 'file'" class="kt-shown-folder truncate kt-text-caption text-warm-500" :title="signsShown(item.name)">{{ item.files ? t("question.files", { n: item.files }) : item.pick ? signsShown(baseName(item.name)) : item.path ? signsShown(folderOf(item.name)) : "" }}</span>
          <span v-if="item.kind === 'pearl'" class="shrink-0 kt-text-caption text-warm-500">{{ t("pearl.version", { n: item.number }) }}</span>
          <span class="shrink-0 text-warm-400" :class="item.kind === 'link' ? 'i-carbon-launch' : 'i-carbon-chevron-right'" />
        </component>
        <LeaveOut v-if="version && !item.option && !(item.files > 1)" :version="version" :place="shownName(item)" />
      </div>
    </template>
  </div>
</template>

<script setup>
import { signsShown } from "@/design/format/signs"
import { computed, ref } from "vue"

import { shownIcon, shownKind, shownLabel, shownName } from "@/features/questions/model"
import { isLeftOut } from "@/features/questions/remarks"
import LeaveOut from "@/features/questions/shown/LeaveOut.vue"
import { baseName } from "@/features/files/languageOf"
import { pathEnd } from "@/state/waiting/approval"
import { useI18n } from "@/platform/i18n/i18n"

/** What a question gives to look at, a row each, pictures side by side; emits `open(item)`. With the id `version` each can be left out of a yes. */
const props = defineProps({ items: { type: Array, required: true }, version: { type: String, default: "" } })
defineEmits(["open"])

const { t } = useI18n()
const broken = ref([])
const pictured = (item) => shownKind(item) === "image" && item.url && !broken.value.includes(item.key)
const pictures = computed(() => props.items.filter(pictured).length)
const isOut = (item) => !!props.version && isLeftOut(props.version, shownName(item))
const folderOf = (path) => pathEnd(path.slice(0, -baseName(path).length).replace(/[\\/]$/, ""), 28)
</script>

<style scoped>
.kt-shown-list {
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  gap: 0.375rem;
}
.kt-shown-list.is-many {
  grid-template-columns: repeat(auto-fill, minmax(min(100%, 9.5rem), 1fr));
}
.kt-shown-line {
  grid-column: 1 / -1;
}
.kt-shown-row {
  display: flex;
  flex: 1;
  align-items: center;
  gap: 0.5rem;
  width: 100%;
  min-width: 0;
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
.is-out .kt-shown-row,
.is-out .kt-shown-picture img {
  opacity: 0.4;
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
.is-many .kt-shown-picture,
.is-many .kt-shown-picture img {
  width: 100%;
}
.is-many .kt-shown-picture img {
  aspect-ratio: 4 / 3;
}
@media (pointer: coarse) {
  .kt-shown-row {
    min-height: 2.75rem;
  }
}
</style>
