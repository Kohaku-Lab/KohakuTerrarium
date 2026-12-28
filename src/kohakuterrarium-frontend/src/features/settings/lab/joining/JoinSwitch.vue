<template>
  <SettingsGroup data-place="machines-join" data-test="join-switch">
    <SettingsRow :title="t('joining.title')" :hint="t('joining.hint')" :status="note" :tone="tone" :inline="!status.given">
      <template v-if="joining.isOn && status.machines" #detail>
        <p class="kt-text-caption mt-1 text-warm-700 dark:text-warm-200" data-test="join-running">{{ t("joining.running", { creatures: status.creatures, machines: status.machines }) }}</p>
      </template>
      <el-switch v-if="!status.given" :model-value="joining.isOn" :loading="joining.busy" :aria-label="t('joining.title')" data-control="machine.switch" @change="(on) => joining.change({ on })" />
    </SettingsRow>
    <template v-if="!status.given">
      <div role="radiogroup" :aria-label="t('joining.title')" class="divide-y divide-[var(--v2-line)]">
        <button v-for="place in PLACES" :key="place" type="button" role="radio" :aria-checked="status.place === place" :disabled="joining.busy" class="w-full px-4 py-3 flex items-start gap-3 text-left bg-transparent border-none cursor-pointer hover:bg-warm-200/60 dark:hover:bg-warm-800/40" :data-control="`machine.place:${place}`" @click="choose(place)">
          <span class="mt-0.5 shrink-0 kt-text-emphasis" :class="status.place === place ? 'i-carbon-radio-button-checked text-iolite dark:text-iolite-light' : 'i-carbon-radio-button text-warm-400'" aria-hidden="true" />
          <span class="flex-1 min-w-0">
            <span class="block kt-text-body font-medium text-warm-800 dark:text-warm-100">{{ t(`joining.place.${place}`) }}</span>
            <span class="block mt-0.5 kt-text-caption text-warm-500">{{ hints[place] }}</span>
            <span v-if="place === 'home' && !encrypted" class="block mt-0.5 kt-text-caption text-amber-shadow dark:text-amber-light" data-test="join-unencrypted">{{ t("joining.place.home.warn") }}</span>
          </span>
        </button>
      </div>
      <div>
        <button type="button" class="w-full px-4 py-3 flex items-center gap-2 text-left bg-transparent border-none cursor-pointer kt-text-body text-warm-600 dark:text-warm-300 hover:bg-warm-200/60 dark:hover:bg-warm-800/40" :aria-expanded="more" data-test="join-more" @click="more = !more"><span class="-ml-1 kt-text-caption" :class="more ? 'i-carbon-chevron-down' : 'i-carbon-chevron-right'" aria-hidden="true" />{{ t("joining.more") }}</button>
        <div v-if="more" class="border-t border-[var(--v2-line)] divide-y divide-[var(--v2-line)]">
          <SettingsRow :title="t('joining.port')" :hint="t('joining.port.hint')">
            <NumberInput :model-value="status.port" :min="1" :max="65535" :precision="0" :controls="false" :disabled="joining.busy" :aria-label="t('joining.port')" class="!w-28" data-test="join-port" @change="setPort" />
          </SettingsRow>
          <SettingsRow :title="t('joining.address')" :hint="t('joining.address.hint')">
            <el-input v-model="address" class="md:!w-64" spellcheck="false" :disabled="joining.busy" :placeholder="t('joining.address.placeholder')" :aria-label="t('joining.address')" data-test="join-address" @change="setAddress" />
          </SettingsRow>
          <SettingsRow v-if="joining.isOn" :title="t('joining.code')" :hint="t('joining.code.hint')">
            <KButton size="sm" :disabled="joining.busy" data-test="join-renew" @click="renew">{{ t("joining.code.renew") }}</KButton>
          </SettingsRow>
        </div>
      </div>
    </template>
    <SettingsRow v-else :title="t('joining.code')" :hint="t('joining.code.hint')">
      <KButton size="sm" :disabled="joining.busy" data-test="join-renew" @click="renew">{{ t("joining.code.renew") }}</KButton>
    </SettingsRow>
  </SettingsGroup>
</template>

<script setup>
import { computed, ref, watch } from "vue"
import { ElMessage, ElMessageBox } from "element-plus"

import KButton from "@/design/ActionButton.vue"
import NumberInput from "@/design/form/NumberInput.vue"
import SettingsGroup from "@/design/settings/SettingsGroup.vue"
import SettingsRow from "@/design/settings/SettingsRow.vue"
import { joinEncryption } from "@/features/cluster/joinAddress"
import { useJoiningStore } from "@/features/settings/lab/joining/joining"
import { useI18n } from "@/platform/i18n/i18n"

/** The switch that lets other machines join, where they do, and what is in the way. */
const PLACES = ["home", "here"]

const { t } = useI18n()
const joining = useJoiningStore()
const status = computed(() => joining.status)
const more = ref(false)
const address = ref("")
watch(
  () => status.value.own_address,
  (own) => (address.value = own),
  { immediate: true },
)

const encrypted = computed(() => joinEncryption(status.value.own_address) === "encrypted")
const hints = computed(() => {
  const found = status.value.home_address
  return {
    home: found ? t("joining.place.home.found", { address: found }) : t("joining.place.home.none"),
    here: t("joining.place.here.hint"),
  }
})

function because(reason, detail) {
  return t(`joining.reason.${reason}`, { port: status.value.port, own: status.value.own_address, detail })
}
const KNOWN = ["address_wrong", "given_at_start"]
const note = computed(() => {
  const refused = joining.refused
  if (refused) return KNOWN.includes(refused.reason) ? because(refused.reason) : t("joining.failed", { message: refused.message })
  if (status.value.state === "waiting") return because(status.value.reason, status.value.detail)
  if (status.value.state === "closed") return t("joining.off")
  const open = t("joining.open", { address: joining.address })
  return status.value.given ? `${open} · ${t("joining.given")}` : open
})
const tone = computed(() => {
  if (joining.refused || status.value.state === "waiting") return "warn"
  return status.value.state === "open" ? "ok" : "muted"
})

const choose = (place) => place !== status.value.place && joining.change({ place })
const setPort = (port) => port && port !== status.value.port && joining.change({ port })
const setAddress = (text) => joining.change({ address: text.trim() })

async function renew() {
  try {
    await ElMessageBox.confirm(t("joining.code.confirm"), {
      confirmButtonText: t("joining.code.renew"),
      cancelButtonText: t("common.cancel"),
      type: "warning",
    })
  } catch {
    return
  }
  if (await joining.renew()) ElMessage.success(t("joining.code.renewed"))
}
</script>
