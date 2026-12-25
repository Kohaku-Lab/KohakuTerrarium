<template>
  <SectionShell :title="t('computer.section')" :hint="t('computer.desc')" :error="error" bare>
    <template #aside>
      <div class="flex flex-wrap items-center gap-2">
        <LessonEntry id="computer" />
        <NodeScope v-model="node" />
        <KButton size="sm" icon="i-carbon-renew" data-test="computer-reload" @click="lookAgain">{{ t("common.refresh") }}</KButton>
      </div>
    </template>
    <div class="flex flex-col gap-6" data-test="computer-settings">
      <BrowserGroup ref="browser" :node="node" />
      <ConverterGroup ref="converter" :node="node" />
      <template v-if="settings">
        <SettingsGroup data-place="computer-places" :title="t('computer.places.title')" :description="t('computer.places.hint')">
          <PlaceRow v-for="place in places" :key="place.id" :place="place" :first="place.id === first" :busy="busy" @choose="choose(place, $event)" @set-up="setUp(place)" @control="(name, value) => run(() => computerAPI.control(node, place.id, name, value))" @clear="clear(place)" />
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
  </SectionShell>
</template>

<script setup>
import { computed, onMounted, ref, watch } from "vue"

import SectionShell from "@/features/session/settings/SectionShell.vue"
import KButton from "@/design/ActionButton.vue"
import SettingsGroup from "@/design/settings/SettingsGroup.vue"
import SettingsRow from "@/design/settings/SettingsRow.vue"
import NodeScope from "@/features/cluster/NodeScope.vue"
import { formatBytes } from "@/features/chat/composer/chatAttachments"
import ConverterGroup from "@/features/converter/ConverterGroup.vue"
import LessonEntry from "@/features/pointing/lessons/LessonEntry.vue"
import BrowserGroup from "@/features/settings/computer/BrowserGroup.vue"
import LicenceDialog from "@/features/settings/computer/LicenceDialog.vue"
import PlaceRow from "@/features/settings/computer/PlaceRow.vue"
import { computerAPI } from "@/features/settings/computer/computerApi"
import { usePolled } from "@/features/settings/computer/usePolled"
import { apiErrorDetail } from "@/platform/api/apiErrors"
import { useI18n } from "@/platform/i18n/i18n"
import { useServerChanged } from "@/platform/ws/serverChanges/useServerChanged"

/** Settings: the browser of the creatures, what opens the sounds and videos they get, the places where they work at a screen, what a new desktop reaches, and the desktops that are kept. */
/** A place of another system than this machine's can never be used here. */
const FOREIGN = new Set(["not_linux", "not_windows", "not_macos"])

const { t } = useI18n()
const node = ref("_host")
const browser = ref(null)
const converter = ref(null)
const {
  value: settings,
  error,
  busy,
  take,
  run,
} = usePolled(
  () => computerAPI.read(node.value),
  (now) => now.known.some((place) => place.status === "setting_up" || (place.chosen && place.reason === "permissions_missing")),
)
const desks = ref([])
/** The place whose licences the user is reading, and these. */
const asking = ref(null)

const places = computed(() => settings.value.known.filter((place) => !FOREIGN.has(place.reason) || place.chosen))
/** The place to begin with, while there is none to work at. */
const first = computed(() => (places.value.some((place) => place.status === "ready") ? "" : places.value.find((place) => place.status === "can_set_up")?.id))
const factsOf = (desk) => [t(`computer.place.${desk.place}`), desk.size_bytes == null ? "" : formatBytes(desk.size_bytes)].filter(Boolean).join(", ")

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
  await Promise.all([take(), readDesks()])
}

const lookAgain = () => Promise.all([look(), browser.value.look(), converter.value.look()])

async function clear(place) {
  await run(() => computerAPI.clear(node.value, place.id))
  await readDesks()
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
useServerChanged(["settings"], () => busy.value || take())
</script>
