<template>
  <div class="flex flex-col gap-2.5">
    <p v-if="!shelf" class="m-auto kt-text-body text-warm-500" role="status">{{ t("common.loading") }}</p>
    <div v-else-if="!shelf.stickers.length" class="m-auto max-w-72 flex flex-col items-center gap-3 text-center">
      <span class="i-carbon-face-satisfied kt-text-h1 text-warm-400" />
      <p class="m-0 kt-text-body text-warm-600 dark:text-warm-300">{{ t("stickers.about") }}</p>
      <OfferButton :offer="shelf.offer" />
      <p class="m-0 kt-text-caption text-warm-500">{{ licenceOf("").name }}{{ lookOf("kohaku") ? ` · ${nameOf("kohaku")}: ${licenceOf("kohaku").name}` : "" }}</p>
    </div>
    <template v-else>
      <input ref="searchEl" v-model="word" type="search" class="sticker-search kt-v2-b shrink-0 w-full px-3 rounded-lg border bg-transparent text-warm-800 dark:text-warm-100" :class="touch ? 'h-11 kt-text-emphasis' : 'h-8 kt-text-body'" :placeholder="t('stickers.search')" :aria-label="t('stickers.search')" data-test="sticker-search" />
      <div class="sticker-faces kt-tap shrink-0 flex gap-1 overflow-x-auto" role="radiogroup" :aria-label="t('stickers.character')">
        <button type="button" role="radio" class="sticker-face" :class="{ 'is-chosen': !who }" :aria-checked="!who" @click="who = ''">{{ t("stickers.all") }}</button>
        <button v-for="one in figures" :key="one.id" type="button" role="radio" class="sticker-face" :class="{ 'is-chosen': who === one.id }" :aria-checked="who === one.id" :aria-label="one.name" :title="one.name" :data-test="`sticker-who-${one.id}`" @click="who = who === one.id ? '' : one.id">
          <LookFace chosen :id="one.look ? one.id : ''" :size="touch ? 32 : 26"><StickerPicture class="sticker-face__own" :sticker="one.first" /></LookFace>
        </button>
      </div>
      <div class="flex-1 min-h-0 overflow-y-auto overscroll-contain" data-test="sticker-list">
        <template v-for="part in parts" :key="part.title">
          <h3 v-if="part.title" class="m-0 pb-1 kt-text-caption font-medium text-warm-500" :class="{ 'pt-2': part !== parts[0] }">{{ part.title }}</h3>
          <div class="sticker-grid" :class="{ 'sticker-grid--touch': touch }">
            <button v-for="one in part.stickers" :key="one.key" type="button" class="sticker-one" :title="wordsOf(one, locale)" :aria-label="wordsOf(one, locale)" :data-sticker="one.key" @click="emit('pick', one)"><StickerPicture :sticker="one.key" /></button>
          </div>
        </template>
        <p v-if="!parts.some((part) => part.stickers.length)" class="m-0 py-8 text-center kt-text-body text-warm-500">{{ t("stickers.none") }}</p>
        <OfferButton v-if="shelf.offer?.wanted" class="mx-auto my-3" :offer="shelf.offer" />
      </div>
      <p class="kt-v2-line m-0 -mx-3 px-3 py-1.5 shrink-0 border-t kt-text-caption text-warm-500" data-test="sticker-licence">
        <template v-for="(row, i) in licences" :key="row.id"
          ><template v-if="i"> · </template>{{ row.of
          }}<template v-if="row.license"
            >{{ row.between }}<a v-if="row.link" :href="row.link" target="_blank" rel="noopener noreferrer" class="text-inherit underline">{{ row.license }}</a
            ><template v-else>{{ row.license }}</template></template
          ></template
        >
      </p>
    </template>
  </div>
</template>

<script setup>
import { computed, nextTick, onMounted, ref } from "vue"

import LookFace from "@/features/looks/figure/LookFace.vue"
import { lookName, lookOf } from "@/features/looks/store/catalog"
import { licenceOf } from "@/features/looks/store/licence"
import OfferButton from "@/features/stickers/OfferButton.vue"
import StickerPicture from "@/features/stickers/StickerPicture.vue"
import { licencesOf, loadStickers, mixFigures, recentStickers, stickersHere, wordsOf } from "@/features/stickers/store"
import { useI18n } from "@/platform/i18n/i18n"

/** Every sticker to choose from: those used last, by word and by who is on it. Emits `pick` with one. */
const props = defineProps({ touch: { type: Boolean, default: false } })
const emit = defineEmits(["pick"])

const { t, locale } = useI18n()
const shelf = computed(stickersHere)
const word = ref("")
const who = ref("")
const searchEl = ref(null)
// What was used last keeps its place while the panel is open.
const recent = ref([])
onMounted(async () => {
  await loadStickers()
  recent.value = recentStickers()
  await nextTick()
  // On a touch screen the keyboard would cover the pictures.
  if (!props.touch) searchEl.value?.focus({ preventScroll: true })
})

const nameOf = (id) => {
  const look = lookOf(id)
  if (look) return lookName(look, locale.value)
  const says = shelf.value?.packs?.find((pack) => pack.names?.[id])?.names[id]
  return says ? wordsOf({ says }, locale.value) : id
}
const figures = computed(() => {
  const found = new Map()
  for (const one of shelf.value?.stickers || []) for (const id of one.who) if (!found.has(id)) found.set(id, { id, first: one.key, look: !!lookOf(id), name: nameOf(id) })
  return [...found.values()]
})

const texts = computed(() => new Map((shelf.value?.stickers || []).map((one) => [one.key, [...Object.values(one.says), ...one.find, ...one.who.map(nameOf)].join("\n").toLowerCase()])))
const mixed = computed(() => mixFigures(shelf.value?.stickers || []))
const found = computed(() => {
  const words = word.value.toLowerCase().split(/\s+/).filter(Boolean)
  return mixed.value.filter((one) => (!who.value || one.who.includes(who.value)) && words.every((part) => texts.value.get(one.key).includes(part)))
})
const parts = computed(() => {
  if (word.value.trim() || who.value || !recent.value.length) return [{ title: "", stickers: found.value }]
  return [
    { title: t("stickers.recent"), stickers: recent.value },
    { title: t("stickers.all"), stickers: found.value },
  ]
})
const licences = computed(() => {
  const seen = parts.value.flatMap(({ stickers }) => stickers)
  return licencesOf(shelf.value.packs, seen.length ? seen : shelf.value.stickers).map(({ pack, who: id, license, link, first }) => ({
    id: `${pack.id}/${id}`,
    of: first ? [pack.title, pack.by].filter(Boolean).join(", ") : nameOf(id),
    between: first ? ", " : ": ",
    license,
    link,
  }))
})
</script>

<style scoped>
.sticker-search:focus {
  outline: 0;
  border-color: var(--kg-mark-iolite);
}
.sticker-faces {
  scrollbar-width: none;
}
.sticker-face {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  flex: none;
  min-width: 2rem;
  min-height: 2rem;
  padding: 0.1875rem;
  border: 0;
  border-radius: 999px;
  background: none;
  color: var(--kg-text-2);
  font: inherit;
  font-size: var(--kt-fs-caption);
  cursor: pointer;
}
.sticker-face:first-child {
  padding-inline: 0.625rem;
}
.sticker-face:hover {
  background: color-mix(in srgb, var(--kg-text) 8%, transparent);
}
.sticker-face.is-chosen {
  background: var(--kg-wash-iolite);
  color: var(--kg-ink-iolite);
  box-shadow: inset 0 0 0 1.5px var(--kg-mark-iolite);
}
.sticker-face__own {
  width: 1.625rem;
  height: 1.625rem;
  object-fit: contain;
}
.sticker-grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(4.5rem, 1fr));
  gap: 0.125rem;
}
.sticker-grid--touch {
  grid-template-columns: repeat(auto-fill, minmax(5rem, 1fr));
}
.sticker-one {
  aspect-ratio: 1;
  padding: 0.25rem;
  border: 0;
  border-radius: 0.625rem;
  background: none;
  cursor: pointer;
}
.sticker-one:hover,
.sticker-one:focus-visible {
  background: color-mix(in srgb, var(--kg-text) 8%, transparent);
}
.sticker-one :deep(img) {
  display: block;
  width: 100%;
  height: 100%;
  object-fit: contain;
}
</style>
