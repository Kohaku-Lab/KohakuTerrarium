<template>
  <div class="flex flex-col gap-1" role="radiogroup" :aria-label="t('worksAt.title')" data-test="place-list">
    <span v-if="label" class="kt-text-body font-medium text-warm-600 dark:text-warm-300">{{ label }}</span>
    <div class="kt-v2-edge rounded-xl border overflow-hidden">
      <PlaceRow :name="machineName('_host', t)" :chosen="!place && node === '_host'" icon="i-carbon-laptop" test-id="here" :disabled="disabled" @pick="choose('_host', '')" />
      <template v-if="places.choices.length || places.mayChange">
        <p class="m-0 px-3 pt-2 pb-1 kt-text-caption text-warm-500">{{ t("worksAt.toolsThere") }}</p>
        <PlaceRow v-for="one in places.choices" :key="one.id" :name="one.name" :detail="detailOf(one)" :chosen="places.choiceOf(place) === one" :icon="ICONS[one.kind]" :test-id="one.name" :disabled="disabled" @pick="choose(node || '_host', one.id)" @contextmenu="openRowMenu">
          <button v-if="places.mayChange" type="button" class="kt-tap-around shrink-0 w-7 h-7 flex items-center justify-center rounded text-warm-500 hover:bg-warm-200/60 dark:hover:bg-warm-800" :title="t('worksAt.more', { name: signsShown(one.name) })" :aria-label="t('worksAt.more', { name: signsShown(one.name) })" data-row-more :data-test="`place-more-${one.name}`" @click.stop="openMenu($event, one)"><span class="i-carbon-overflow-menu-horizontal" /></button>
        </PlaceRow>
        <button v-if="places.mayChange" type="button" class="w-full min-h-9 [@media(pointer:coarse)]:min-h-11 px-3 py-1.5 flex items-center gap-2.5 text-left bg-transparent border-none kt-text-body text-iolite dark:text-iolite-light hover:bg-iolite/10" :disabled="disabled" data-test="place-add" @click="$emit('add')"><span class="i-carbon-add shrink-0" />{{ t("worksAt.add") }}</button>
      </template>
      <template v-if="machines.length">
        <p class="m-0 px-3 pt-2 pb-1 kt-text-caption text-warm-500">{{ t("worksAt.movesThere") }}</p>
        <PlaceRow v-for="one in machines" :key="one.nodeId" :name="machineName(one.nodeId, t)" :chosen="!place && node === one.nodeId" icon="i-carbon-virtual-machine" :test-id="one.nodeId" :disabled="disabled" @pick="choose(one.nodeId, '')" />
      </template>
    </div>
    <SitePicker v-if="place && machines.length" :model-value="node" :label="t('worksAt.livesOn')" execution-target data-test="place-lives-on" @update:model-value="choose($event, place)" />
    <GraphContextMenu v-if="menu" :x="menu.x" :y="menu.y" :title="menu.one.name" :items="menuItems" @pick="act" @close="menu = null" />
    <PlaceChange v-if="changing" :place="changing" @close="changing = null" @renamed="renamed" />
    <PlaceRemove v-if="removing" :place="removing" @close="removing = null" @removed="gone(removing.id)" />
  </div>
</template>

<script setup>
import { computed, onMounted, ref } from "vue"

import { openRowMenu } from "@/design/menu/rowMenu"
import { signsShown } from "@/design/format/signs"
import GraphContextMenu from "@/design/menu/GraphContextMenu.vue"
import SitePicker from "@/features/cluster/SitePicker.vue"
import PlaceChange from "@/features/worksAt/PlaceChange.vue"
import PlaceRemove from "@/features/worksAt/PlaceRemove.vue"
import PlaceRow from "@/features/worksAt/PlaceRow.vue"
import { useI18n } from "@/platform/i18n/i18n"
import { useClusterStore } from "@/state/machines/cluster"
import { machineName } from "@/state/machines/machineName"
import { usePlacesStore } from "@/state/places/places"

/**
 * The one list "Where it works": this computer, the places where only its tools go, and
 * the machines the whole creature moves to. `place` is the id of a place, "" for none,
 * `node` the machine it lives on. `add` asks for the form of a new place.
 */
const props = defineProps({
  node: { type: String, default: "_host" },
  place: { type: String, default: "" },
  label: { type: String, default: "" },
  disabled: { type: Boolean, default: false },
  /** Without the machines of KT, for a creature that lives somewhere already. */
  stays: { type: Boolean, default: false },
})
const emit = defineEmits(["update:node", "update:place", "chosen", "add"])

const ICONS = { ssh: "i-carbon-bare-metal-server", container: "i-carbon-cube", called: "i-carbon-connection-signal" }

const { t } = useI18n()
const places = usePlacesStore()
const cluster = useClusterStore()
const machines = computed(() => (props.stays || !cluster.showPickers ? [] : cluster.sites.filter((one) => one.nodeId !== "_host")))
const menu = ref(null)
const changing = ref(null)
const removing = ref(null)
onMounted(() => places.refresh())

const menuItems = computed(() => {
  const { saved } = menu.value.one
  if (!saved) return [{ id: "remove", icon: "i-carbon-unlink", label: t("worksAt.letGo"), danger: true }]
  return [
    { id: "change", icon: "i-carbon-edit", label: t("worksAt.change") },
    { id: "remove", icon: "i-carbon-trash-can", label: t("worksAt.remove"), danger: true },
  ]
})

function detailOf(one) {
  const at = one.kind === "container" ? t("worksAt.container") : one.kind === "called" ? t("worksAt.calls") : one.base.replace("ssh://", "")
  return [at === one.name ? "" : at, one.folder].filter(Boolean).join(" · ")
}

function choose(node, place) {
  if (!node) return
  if (node !== props.node) emit("update:node", node)
  if (place !== props.place) emit("update:place", place)
  emit("chosen", { node, place, folder: places.choiceOf(place)?.folder || "" })
}

function openMenu(event, one) {
  const box = event.currentTarget.getBoundingClientRect()
  menu.value = { x: box.right, y: box.bottom, one }
}

function act(what) {
  const { one } = menu.value
  menu.value = null
  if (what === "change") changing.value = one
  else if (one.saved) removing.value = one
  else places.letGo(one.name).then(() => gone(one.id))
}

/** What was chosen and is gone is no choice any more. */
function gone(id) {
  if (props.place === id) choose(props.node, "")
}

function renamed({ was, id }) {
  if (props.place === was) choose(props.node, id)
}
</script>
