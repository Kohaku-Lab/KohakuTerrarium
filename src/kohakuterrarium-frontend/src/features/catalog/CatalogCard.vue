<template>
  <article :aria-label="pkg.name" class="card p-3 flex flex-col gap-2 hover:border-iolite/40 transition-colors">
    <!-- Header: icon + name + version + badges -->
    <div class="flex items-start gap-3">
      <div class="w-9 h-9 rounded-lg flex items-center justify-center shrink-0 bg-gradient-to-br" :class="gradientClass">
        <span :class="iconClass" class="text-white kt-text-emphasis" aria-hidden="true" />
      </div>

      <div class="flex-1 min-w-0">
        <div class="flex items-center gap-2 flex-wrap">
          <h3 class="kt-text-body font-semibold text-warm-800 dark:text-warm-200 truncate">{{ pkg.name }}</h3>
          <span class="kt-text-caption font-mono text-warm-500">{{ versionLabel }}</span>
          <span v-if="isOfficial" class="chip-amber !kt-text-caption" :title="t('library.official.hint')">{{ t("library.official") }}</span>
        </div>
        <p class="m-0 mt-0.5 kt-text-caption text-warm-500">{{ [pkg.author, pkg.license, contributions].filter(Boolean).join(" · ") }}</p>
      </div>
    </div>

    <!-- Description -->
    <p v-if="about" class="kt-text-caption text-warm-600 dark:text-warm-400 leading-snug line-clamp-2">
      {{ about }}
    </p>

    <!-- Tags -->
    <div v-if="displayTags.length" class="flex flex-wrap gap-1">
      <TagBadge v-for="tag in displayTags" :key="tag" :tag="tag" @click.stop="$emit('tag-click', tag)" />
    </div>

    <!-- Actions -->
    <div class="flex items-center justify-end gap-1.5 pt-1 mt-auto">
      <span v-if="withdrawn" class="mr-auto kt-text-caption text-amber-shadow dark:text-amber-light" data-test="card-withdrawn">{{ t("library.withdrawn") }}</span>
      <span v-if="installed" class="flex items-center py-1 kt-text-caption text-warm-500" data-test="card-installed">
        <span class="i-carbon-checkmark mr-1" />
        {{ installed.version && installed.version !== "?" ? t("library.installedVersion", { version: installed.version }) : t("library.installed") }}
      </span>
      <button v-if="installed && update && auth.mayChangeHost" type="button" class="btn-primary !py-1 !px-2 !kt-text-body" :disabled="updating" :aria-label="`${t('library.update.toDo', { version: update })}: ${pkg.name}`" data-test="card-update" @click="$emit('update', installed)">
        <span :class="updating ? 'i-carbon-renew kohaku-pulse' : 'i-carbon-arrow-up'" class="mr-1" />
        {{ t("library.update.toDo", { version: update }) }}
      </button>
      <button v-else-if="!installed && auth.mayChangeHost" type="button" class="btn-primary !py-1 !px-2 !kt-text-body" :aria-label="`${t('library.install')}: ${pkg.name}`" :data-control="`package.install:${pkg.name}`" @click="$emit('install', pkg)">
        <span class="i-carbon-download kt-text-body mr-1" />
        {{ t("library.install") }}
      </button>
    </div>
  </article>
</template>

<script setup>
import { computed } from "vue"

import TagBadge from "@/features/catalog/TagBadge.vue"
import { isWithdrawn, offeredVersion, updateFor } from "@/features/catalog/updates"
import { useAuthStore } from "@/platform/hosts/auth"
import { useI18n } from "@/platform/i18n/i18n"

const props = defineProps({
  /** What the package is for, in the language of the page. */
  about: { type: String, default: "" },
  pkg: { type: Object, required: true },
  /** This package as it is on this machine, null when it is not. */
  installed: { type: Object, default: null },
  /** Whether it is being updated now. */
  updating: { type: Boolean, default: false },
})

defineEmits(["install", "update", "tag-click"])
const auth = useAuthStore()
const { t } = useI18n()

const isOfficial = computed(() => (props.pkg.tags || []).includes("official"))
const displayTags = computed(() => (props.pkg.tags || []).filter((t) => t !== "official"))

const versionLabel = computed(() => {
  const v = offeredVersion(props.pkg) || props.pkg.versions?.[0]
  return v ? v.tag : "?"
})

const withdrawn = computed(() => isWithdrawn(props.pkg))
const update = computed(() => (props.installed && !props.installed.editable ? updateFor(props.installed, props.pkg) : ""))

// Compact contribution count (used as a secondary label).
const contributions = computed(() => {
  const parts = []
  const tools = props.pkg.tools?.length
  if (tools) parts.push(t("library.tools", { n: tools }))
  const plugins = props.pkg.plugins?.length
  if (plugins) parts.push(t("library.plugins", { n: plugins }))
  return parts.join(" · ")
})

const iconClass = computed(() => {
  const tags = props.pkg.tags || []
  const t = (props.pkg.type || props.pkg.config_type || "").toLowerCase()
  if (tags.includes("terrariums") || t === "terrarium") return "i-carbon-network-3"
  if (tags.includes("plugins") || t === "plugin") return "i-carbon-plug"
  if (tags.includes("tools") || t === "tool") return "i-carbon-tools"
  if (tags.includes("creatures") || t === "creature") return "i-carbon-bot"
  return "i-carbon-cube"
})

const gradientClass = computed(() => {
  const tags = props.pkg.tags || []
  if (tags.includes("terrariums")) return "from-taaffeite to-iolite"
  if (tags.includes("plugins")) return "from-aquamarine to-sapphire"
  if (tags.includes("tools")) return "from-sage to-aquamarine"
  if (tags.includes("creatures")) return "from-iolite to-taaffeite"
  return "from-warm-500 to-warm-700"
})
</script>

<style scoped>
.line-clamp-2 {
  display: -webkit-box;
  -webkit-line-clamp: 2;
  -webkit-box-orient: vertical;
  overflow: hidden;
}
</style>
