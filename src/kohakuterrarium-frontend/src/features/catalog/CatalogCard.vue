<template>
  <div class="card p-3 flex flex-col gap-2 hover:border-iolite/40 transition-colors">
    <!-- Header: icon + name + version + badges -->
    <div class="flex items-start gap-3">
      <div class="w-9 h-9 rounded-lg flex items-center justify-center shrink-0 bg-gradient-to-br" :class="gradientClass">
        <span :class="iconClass" class="text-white text-[15px]" aria-hidden="true" />
      </div>

      <div class="flex-1 min-w-0">
        <div class="flex items-center gap-2 flex-wrap">
          <h3 class="text-[13px] font-semibold text-warm-800 dark:text-warm-200 truncate">{{ pkg.name }}</h3>
          <span class="text-[10px] font-mono text-warm-500">{{ versionLabel }}</span>
          <span v-if="isOfficial" class="chip-amber !text-[9px]" :title="t('library.official.hint')">{{ t("library.official") }}</span>
        </div>
        <div class="text-[10px] text-warm-500 mt-0.5 flex items-center gap-2 flex-wrap">
          <span v-if="pkg.author">{{ pkg.author }}</span>
          <span v-if="pkg.author && pkg.license">·</span>
          <span v-if="pkg.license">{{ pkg.license }}</span>
          <span v-if="contributions" :title="contributionsTooltip">· {{ contributions }}</span>
        </div>
      </div>
    </div>

    <!-- Description -->
    <p v-if="pkg.description" class="text-[11px] text-warm-600 dark:text-warm-400 leading-snug line-clamp-2">
      {{ pkg.description }}
    </p>

    <!-- Tags -->
    <div v-if="displayTags.length" class="flex flex-wrap gap-1">
      <TagBadge v-for="tag in displayTags" :key="tag" :tag="tag" @click.stop="$emit('tag-click', tag)" />
    </div>

    <!-- Actions -->
    <div class="flex items-center justify-end gap-1.5 pt-1 mt-auto">
      <button v-if="installed" type="button" class="btn-ghost !text-[11px]" disabled>
        <span class="i-carbon-checkmark text-[10px] mr-1" />
        {{ t("library.installed") }}
      </button>
      <button v-else-if="auth.mayChangeHost" type="button" class="btn-primary !py-1 !px-2 !text-[11px]" :data-control="`package.install:${pkg.name}`" @click="$emit('install', pkg)">
        <span class="i-carbon-download text-[10px] mr-1" />
        {{ t("library.install") }}
      </button>
    </div>
  </div>
</template>

<script setup>
import { computed } from "vue"

import TagBadge from "@/features/catalog/TagBadge.vue"
import { useAuthStore } from "@/platform/hosts/auth"
import { useI18n } from "@/platform/i18n/i18n"

const props = defineProps({
  pkg: { type: Object, required: true },
  /** Whether this package is on this machine already. */
  installed: { type: Boolean, default: false },
})

defineEmits(["install", "tag-click"])
const auth = useAuthStore()
const { t } = useI18n()

const isOfficial = computed(() => (props.pkg.tags || []).includes("official"))
const displayTags = computed(() => (props.pkg.tags || []).filter((t) => t !== "official"))

const versionLabel = computed(() => {
  const v = props.pkg.versions?.[0]
  return v ? v.tag : "?"
})

// Compact contribution count (used as a secondary label).
const contributions = computed(() => {
  const parts = []
  const tools = props.pkg.tools?.length
  if (tools) parts.push(t("library.tools", { n: tools }))
  const plugins = props.pkg.plugins?.length
  if (plugins) parts.push(t("library.plugins", { n: plugins }))
  return parts.join(" · ")
})
const contributionsTooltip = computed(() => contributions.value || "")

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
