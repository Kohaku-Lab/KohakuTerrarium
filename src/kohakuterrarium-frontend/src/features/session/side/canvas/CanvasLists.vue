<template>
  <div ref="root" class="canvas-lists" data-test="canvas-menu">
    <template v-if="kind === 'entries'">
      <label v-if="searches" class="canvas-search kt-v2-edge">
        <span class="i-carbon-search shrink-0" />
        <input v-model="query" type="text" enterkeyhint="search" autocomplete="off" spellcheck="false" :placeholder="t('pearl.find')" :aria-label="t('pearl.find')" data-test="canvas-find" />
        <button v-if="query" type="button" class="kt-tap-around shrink-0 flex" :aria-label="t('common.clear')" @click="query = ''"><span class="i-carbon-close" /></button>
      </label>
      <template v-for="group in groups" :key="group.head">
        <div class="canvas-head">{{ group.head }}</div>
        <div v-for="entry in group.items" :key="entry.key" class="canvas-item-row">
          <button type="button" class="canvas-item" :class="{ 'canvas-item-on': entry.key === active?.key }" data-test="canvas-entry" data-control="canvas.entry" @click="$emit('entry', entry)">
            <span :class="entry.icon" class="shrink-0 kt-text-emphasis" />
            <span class="canvas-item-text"
              ><b>{{ entry.name }}</b
              ><small v-if="entry.pearl">{{ entryDetail(entry.pearl) }}</small
              ><small v-else-if="entry.draft">{{ t("pearl.writing", { size: formatBytes(entry.draft.chars) }) }}</small></span
            >
          </button>
          <button v-if="entry.local" type="button" class="canvas-item-drop" :title="t('pearl.remove')" :aria-label="t('pearl.remove')" data-test="canvas-remove" @click="$emit('remove', entry)"><span class="i-carbon-close" /></button>
        </div>
      </template>
      <p v-if="!groups.length" class="canvas-foot" data-test="canvas-no-match">{{ t("pearl.list.noMatch") }}</p>
      <p v-if="hasPearls && !query" class="canvas-foot">{{ t("pearl.what") }}</p>
    </template>
    <template v-else-if="kind === 'versions'">
      <button v-for="item in versions" :key="item.version_id" type="button" class="canvas-item" :class="{ 'canvas-item-on': item === version }" data-test="canvas-version" @click="$emit('version', item)">
        <span class="canvas-number">{{ item.number }}</span>
        <span class="canvas-item-text"
          ><b>{{ changeText(item.change, t) }}</b
          ><small>{{ versionDetail(item) }}</small></span
        >
      </button>
    </template>
    <template v-else>
      <button v-for="action in actions" :key="action.id" type="button" class="canvas-item" :class="{ 'canvas-item-red': action.red }" :data-test="`canvas-${action.id}`" @click="$emit('action', action.id)">
        <span :class="action.icon" class="shrink-0 kt-text-emphasis" /><span class="canvas-item-text">{{ action.label }}</span>
      </button>
    </template>
  </div>
</template>

<script setup>
import { computed, onMounted, ref } from "vue"

import { changeText } from "@/features/canvas/cards/pearlText"
import { formatBytes } from "@/features/chat/composer/chatAttachments"
import { useI18n } from "@/platform/i18n/i18n"
import { CLOCK, dateText } from "@/platform/time/dateText"

/** The three lists behind the canvas header: what is on the canvas, the versions of one pearl, and more actions. */
const props = defineProps({
  kind: { type: String, required: true },
  entries: { type: Array, default: () => [] },
  active: { type: Object, default: null },
  version: { type: Object, default: null },
  actions: { type: Array, default: () => [] },
})
defineEmits(["entry", "remove", "version", "action"])

// From more pearls on than are seen at one glance, they can be searched.
const AT_A_GLANCE = 10

const { t } = useI18n()
const query = ref("")
const searches = computed(() => props.entries.filter((entry) => entry.pearl).length > AT_A_GLANCE)

// The list opens at what is shown, however long it is.
const root = ref(null)
onMounted(() => root.value.querySelector(".canvas-item-on")?.scrollIntoView?.({ block: "nearest" }))

const groups = computed(() =>
  [
    { head: t("pearl.inSession"), items: found.value.filter((entry) => entry.pearl || entry.draft) },
    { head: t("pearl.other"), items: found.value.filter((entry) => entry.local) },
  ].filter((group) => group.items.length),
)
const hasPearls = computed(() => props.entries.some((entry) => entry.pearl))
const makers = computed(() => new Set(props.entries.filter((entry) => entry.pearl).map((entry) => entry.pearl.creature)))
const versions = computed(() => [...(props.active?.pearl?.versions || [])].reverse())

/** The entries whose name has every word. */
const found = computed(() => {
  const words = searches.value ? query.value.toLowerCase().split(/\s+/).filter(Boolean) : []
  return props.entries.filter(({ name }) => words.every((word) => name.toLowerCase().includes(word)))
})

function entryDetail(pearl) {
  const parts = [t(`pearl.kind.${pearl.kind}`), t("pearl.version", { n: pearl.latest.number })]
  if (makers.value.size > 1) parts.unshift(pearl.creature)
  return parts.join(" · ")
}

function madeAt(seconds) {
  if (!seconds) return ""
  const date = new Date(seconds * 1000)
  const today = date.toDateString() === new Date().toDateString()
  return dateText(date, today ? CLOCK : { month: "short", day: "numeric", ...CLOCK })
}

function versionDetail(item) {
  const maker = item.by || (item.made_by === "user" ? t("pearl.byYou") : props.active.pearl.creature)
  return [maker, madeAt(item.made_at), item === props.active.pearl.latest ? t("pearl.latest") : ""].filter(Boolean).join(" · ")
}
</script>

<style scoped>
.canvas-lists {
  padding: 0.375rem;
  font-size: var(--kt-fs-body);
}
.canvas-search {
  position: sticky;
  z-index: 1;
  top: 0.375rem;
  display: flex;
  align-items: center;
  gap: 0.5rem;
  height: 2.25rem;
  padding: 0 0.625rem;
  border-width: 1px;
  border-radius: 0.5rem;
  background: var(--color-card);
  color: var(--color-text-muted);
}
.canvas-search:focus-within {
  border-color: var(--kg-edge-iolite);
}
.canvas-search input {
  flex: 1;
  min-width: 0;
  height: 100%;
  border: 0;
  outline: none;
  background: none;
  color: var(--color-text);
  font-size: inherit;
}
.canvas-head {
  padding: 0.375rem 0.625rem 0.25rem;
  color: var(--color-text-muted, #7a7570);
  font-size: var(--kt-fs-caption);
}
.canvas-foot {
  margin: 0.25rem 0 0;
  padding: 0.375rem 0.625rem 0.25rem;
  color: var(--color-text-muted, #7a7570);
  font-size: var(--kt-fs-caption);
}
.canvas-item-row {
  display: flex;
  align-items: center;
}
.canvas-item {
  display: flex;
  flex: 1;
  align-items: center;
  gap: 0.625rem;
  width: 100%;
  min-width: 0;
  min-height: 2.25rem;
  padding: 0.3125rem 0.625rem;
  border-radius: 0.5rem;
  color: var(--color-text, inherit);
  text-align: left;
}
.canvas-item:hover,
.canvas-item-drop:hover {
  background: rgba(140, 130, 120, 0.14);
}
.canvas-item-on {
  background: var(--kg-wash-iolite);
}
.canvas-item-red {
  color: var(--kg-ink-coral);
}
.canvas-item-text {
  flex: 1;
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  unicode-bidi: plaintext;
  white-space: nowrap;
}
.canvas-item-text > * {
  display: block;
  overflow: hidden;
  text-overflow: ellipsis;
  unicode-bidi: plaintext;
}
.canvas-item-text > b {
  display: -webkit-box;
  -webkit-box-orient: vertical;
  -webkit-line-clamp: 2;
  overflow-wrap: anywhere;
  white-space: normal;
  font-weight: 500;
}
.canvas-item-text > small {
  color: var(--color-text-muted, #7a7570);
  font-size: var(--kt-fs-caption);
}
.canvas-item-drop {
  display: grid;
  flex: none;
  place-items: center;
  width: 2rem;
  height: 2rem;
  border-radius: 0.5rem;
  color: var(--color-text-muted, #7a7570);
}
.canvas-number {
  flex: none;
  min-width: 1.5rem;
  color: var(--color-text-muted, #7a7570);
  text-align: center;
  font-variant-numeric: tabular-nums;
}
@media (max-width: 767px) {
  .canvas-lists {
    font-size: var(--kt-fs-emphasis);
  }
  .canvas-item {
    min-height: 3rem;
  }
  .canvas-item-text > small,
  .canvas-head,
  .canvas-foot {
    font-size: var(--kt-fs-caption);
  }
  .canvas-item-drop {
    width: 2.75rem;
    height: 2.75rem;
  }
}
</style>
