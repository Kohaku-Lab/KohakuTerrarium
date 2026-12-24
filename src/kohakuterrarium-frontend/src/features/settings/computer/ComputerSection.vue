<template>
  <div class="flex flex-col gap-6" data-test="computer-settings">
    <div class="flex items-center gap-2 max-md:flex-wrap">
      <NodeScope v-model="node" />
      <KButton class="ml-auto max-md:ml-0" size="sm" icon="i-carbon-renew" data-test="computer-reload" @click="look">{{ t("common.refresh") }}</KButton>
    </div>
    <div v-if="error" class="kt-v2-b rounded-lg border border-coral/30 bg-coral/10 px-3 py-2 kt-text-body text-coral-shadow dark:text-coral-light" role="alert">{{ error }}</div>
    <template v-if="settings">
      <SettingsGroup data-place="computer-places" :title="t('computer.places.title')" :description="t('computer.places.hint')">
        <PlaceRow v-for="place in places" :key="place.id" :place="place" :busy="busy" @choose="choose(place, $event)" @set-up="setUp(place)" @control="(name, value) => run(() => computerAPI.control(node, place.id, name, value))" @clear="run(() => computerAPI.clear(node, place.id), true)" />
      </SettingsGroup>
      <SettingsGroup data-place="computer-new" :title="t('computer.new.title')" :description="t('computer.new.hint')">
        <SettingsRow v-for="option in ['network', 'project_folder']" :key="option" :title="t(`computer.new.${option}`)" :hint="t(`computer.new.${option}.hint`)" inline>
          <el-switch :model-value="settings[option]" :disabled="busy" :aria-label="t(`computer.new.${option}`)" :data-option="option" @change="save({ [option]: $event })" />
        </SettingsRow>
      </SettingsGroup>
      <SettingsGroup data-place="computer-desks" v-if="desks.length" :title="t('computer.desks.title')" :description="t('computer.desks.hint')" data-test="computer-desks">
        <SettingsRow v-for="desk in desks" :key="`${desk.place}/${desk.id}`" :title="desk.creature" :hint="factsOf(desk)" :status="desk.running ? t('computer.desks.running') : ''" tone="ok" :data-desk="desk.id" inline>
          <template #detail>
            <div class="kt-text-caption mt-0.5 text-warm-500 truncate">{{ desk.about || t("computer.desks.unknown", { id: desk.session }) }}</div>
          </template>
          <el-popconfirm :title="t('computer.desks.confirm')" width="260" @confirm="removeDesk(desk)">
            <template #reference>
              <KButton size="sm" :disabled="busy">{{ t("common.delete") }}</KButton>
            </template>
          </el-popconfirm>
        </SettingsRow>
      </SettingsGroup>
    </template>
    <LicenceDialog v-if="asking" :licences="asking.licences" @accept="acceptLicences" @close="asking = null" />
  </div>
</template>

<script setup>
import { computed, onBeforeUnmount, onMounted, ref, watch } from "vue"

import KButton from "@/design/ActionButton.vue"
import SettingsGroup from "@/design/settings/SettingsGroup.vue"
import SettingsRow from "@/design/settings/SettingsRow.vue"
import NodeScope from "@/features/cluster/NodeScope.vue"
import { formatBytes } from "@/features/chat/composer/chatAttachments"
import LicenceDialog from "@/features/settings/computer/LicenceDialog.vue"
import PlaceRow from "@/features/settings/computer/PlaceRow.vue"
import { computerAPI } from "@/features/settings/computer/computerApi"
import { apiErrorDetail } from "@/platform/api/apiErrors"
import { useI18n } from "@/platform/i18n/i18n"
import { useServerChanged } from "@/platform/ws/serverChanges/useServerChanged"

/** Settings: the places where creatures work at a screen, what a new desktop reaches, and the desktops that are kept. */
const POLL_MS = 2000
/** A place of another system than this machine's can never be used here. */
const FOREIGN = new Set(["not_linux", "not_windows"])

const { t } = useI18n()
const node = ref("_host")
const settings = ref(null)
const desks = ref([])
const error = ref("")
const busy = ref(false)
/** The place whose licences the user is reading, and these. */
const asking = ref(null)
let timer = 0
let asked = 0

const places = computed(() => settings.value.known.filter((place) => !FOREIGN.has(place.reason) || place.chosen))
const factsOf = (desk) => [t(`computer.place.${desk.place}`), desk.size_bytes == null ? "" : formatBytes(desk.size_bytes)].filter(Boolean).join(" · ")

/** Show what `ask` answers, unless the page asked something newer meanwhile. */
async function take(ask) {
  const mine = ++asked
  clearTimeout(timer)
  try {
    const next = await ask()
    if (mine !== asked) return
    settings.value = next
    error.value = ""
  } catch (err) {
    if (mine === asked) error.value = apiErrorDetail(err)
  }
  const going = settings.value?.known.some((place) => place.status === "setting_up")
  if (mine === asked && going) timer = setTimeout(() => take(() => computerAPI.read(node.value)), POLL_MS)
}

async function readDesks() {
  const from = node.value
  try {
    const found = await computerAPI.desks(from)
    if (from === node.value) desks.value = found
  } catch (err) {
    if (from === node.value) error.value = apiErrorDetail(err)
  }
}

async function look() {
  await Promise.all([take(() => computerAPI.read(node.value)), readDesks()])
}

async function run(ask, changesDesks = false) {
  busy.value = true
  try {
    await take(ask)
    if (changesDesks) await readDesks()
  } finally {
    busy.value = false
  }
}

const save = (values) => run(() => computerAPI.save(node.value, values))

function choose(place, on) {
  const others = settings.value.places.filter((id) => id !== place.id)
  return save({ places: on ? [...others, place.id] : others })
}

/** Set a place up, after the user has read the licences it still needs. */
async function setUp(place) {
  const from = node.value
  busy.value = true
  let licences
  try {
    licences = place.licensed ? await computerAPI.licences(from, place.id) : []
  } catch (err) {
    error.value = apiErrorDetail(err)
    return
  } finally {
    busy.value = false
  }
  if (from !== node.value) return
  if (licences.length) asking.value = { place, licences }
  else await begin(place, [])
}

async function acceptLicences() {
  const { place, licences } = asking.value
  asking.value = null
  await begin(
    place,
    licences.map((licence) => licence.fingerprint),
  )
}

/** Setting a place up means that creatures shall use it; bringing it up to date does not. */
async function begin(place, accepted) {
  error.value = ""
  if (!place.chosen && place.status !== "ready") await choose(place, true)
  if (!error.value) await run(() => computerAPI.setUp(node.value, place.id, accepted))
}

async function removeDesk(desk) {
  busy.value = true
  try {
    await computerAPI.deleteDesk(node.value, desk)
    error.value = ""
  } catch (err) {
    error.value = apiErrorDetail(err)
  } finally {
    busy.value = false
  }
  await readDesks()
}

watch(node, () => {
  settings.value = null
  desks.value = []
  asking.value = null
  look()
})
onMounted(look)
useServerChanged(["settings"], () => busy.value || take(() => computerAPI.read(node.value)))
onBeforeUnmount(() => {
  asked++
  clearTimeout(timer)
})
</script>
