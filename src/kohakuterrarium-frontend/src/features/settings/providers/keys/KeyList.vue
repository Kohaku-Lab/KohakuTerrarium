<template>
  <div class="flex flex-col" data-test="key-list">
    <p class="m-0 kt-text-caption text-warm-500">{{ t("keys.orderHint") }}</p>
    <ol class="m-0 mt-1 p-0 list-none divide-y divide-[var(--v2-line)]">
      <li v-for="(one, index) in keys" :key="one.id" class="py-2 flex flex-col gap-2" :data-key="one.id" :data-key-state="stateOf(one).kind" @contextmenu="openRowMenu">
        <div class="flex items-center gap-1">
          <div class="flex-1 min-w-0">
            <p class="m-0 flex flex-wrap items-baseline gap-x-2 kt-text-body text-warm-800 dark:text-warm-100">
              <InlineName :ref="(el) => (names[one.id] = el)" class="min-w-0 [overflow-wrap:anywhere]" :value="nameOf(one)" :disabled="one.source === 'env'" :rename="(name) => providers.changeKeys(provider, { id: one.id, name })" data-key-name />
              <span class="kt-text-caption text-warm-500 font-mono">{{ one.masked }}</span>
            </p>
            <p v-if="stateOf(one).text || one.source === 'env'" class="m-0 mt-0.5 flex flex-wrap items-center gap-x-3 gap-y-0.5 kt-text-caption">
              <span v-if="stateOf(one).text" class="inline-flex items-center gap-1.5" :class="LOOKS[stateOf(one).kind].text"><span class="shrink-0" :class="LOOKS[stateOf(one).kind].icon" aria-hidden="true" />{{ stateOf(one).text }}</span>
              <span v-if="one.source === 'env'" class="text-warm-500">{{ t("providers.fromVariable", { name: variable }) }}</span>
            </p>
          </div>
          <button type="button" class="btn-icon !w-9 !h-9 disabled:opacity-30" :disabled="!index || moving" :title="t('keys.up')" :aria-label="`${t('keys.up')}: ${nameOf(one)}`" data-key-do="up" @click="move(index, -1)"><span class="i-carbon-arrow-up" aria-hidden="true" /></button>
          <button type="button" class="btn-icon !w-9 !h-9 disabled:opacity-30" :disabled="index === keys.length - 1 || moving" :title="t('keys.down')" :aria-label="`${t('keys.down')}: ${nameOf(one)}`" data-key-do="down" @click="move(index, 1)"><span class="i-carbon-arrow-down" aria-hidden="true" /></button>
          <el-dropdown class="shrink-0 -mr-2.5 [@media(pointer:coarse)]:-mr-3.5" trigger="click" placement="bottom-end" @command="(item) => item.run()">
            <button type="button" class="btn-icon !w-9 !h-9" :title="t('settings.providers.more')" :aria-label="`${t('settings.providers.more')}: ${nameOf(one)}`" data-row-more data-key-menu><span class="i-carbon-overflow-menu-horizontal" aria-hidden="true" /></button>
            <template #dropdown>
              <el-dropdown-menu>
                <el-dropdown-item v-for="item in itemsOf(one, index)" :key="item.id" :command="item" :data-key-do="item.id">{{ item.label }}</el-dropdown-item>
              </el-dropdown-menu>
            </template>
          </el-dropdown>
        </div>
        <KeyEditor v-if="providers.isEditing(provider, one.id)" :model-value="providers.typed" :name="`${provider} · ${nameOf(one)}`" :place="providers.keysPlace" @update:model-value="providers.type" @save="providers.saveTyped" @cancel="providers.editKey('')" />
        <ProviderLook :look="providers.looks[`${provider}/${one.id}`]" />
      </li>
    </ol>
    <label class="mt-1 pt-3 flex items-center gap-3 border-0 border-t border-solid border-[var(--v2-line)]">
      <el-switch :model-value="rotate" size="small" :aria-label="t('keys.rotate')" data-test="keys-rotate" @update:model-value="providers.changeKeys(provider, { rotate: $event })" />
      <span class="min-w-0">
        <span class="block kt-text-body text-warm-800 dark:text-warm-100">{{ t("keys.rotate") }}</span>
        <span class="block kt-text-caption text-warm-500">{{ t("keys.rotateHint") }}</span>
      </span>
    </label>
  </div>
</template>

<script setup>
import { reactive, ref } from "vue"
import { ElDropdown, ElDropdownItem, ElDropdownMenu, ElMessageBox, ElSwitch } from "element-plus"

import { openRowMenu } from "@/design/menu/rowMenu"
import InlineName from "@/design/InlineName.vue"
import { keyName, keyState } from "@/features/models/keys/keyState"
import KeyEditor from "@/features/settings/providers/keys/KeyEditor.vue"
import ProviderLook from "@/features/settings/providers/ProviderLook.vue"
import { useI18n } from "@/platform/i18n/i18n"

/**
 * The keys of the provider `provider` in the order in which KT uses them: how each one is, what
 * can be done with it, and whether KT goes on with the next one when one is refused.
 */
const props = defineProps({
  provider: { type: String, required: true },
  title: { type: String, required: true }, // what people call the provider
  keys: { type: Array, required: true }, // of `/settings/keys`
  rotate: { type: Boolean, default: true },
  variable: { type: String, default: "" }, // the one of the environment that holds a key
  providers: { type: Object, required: true }, // of `useProviders`
})

const LOOKS = {
  used: { icon: "i-carbon-checkmark text-sage", text: "text-warm-600 dark:text-warm-300" },
  limited: { icon: "i-carbon-time", text: "text-amber-shadow dark:text-amber-light" },
  spent: { icon: "i-carbon-warning-alt", text: "text-coral-shadow dark:text-coral-light" },
  wrong: { icon: "i-carbon-warning-alt", text: "text-coral-shadow dark:text-coral-light" },
}

const { t } = useI18n()
const names = reactive({})
const moving = ref(false)
const nameOf = (one) => keyName(one.name, t)
const stateOf = (one) => keyState(one, t, props.providers.keysRead)

async function order(ids) {
  moving.value = true
  await props.providers.changeKeys(props.provider, { order: ids })
  moving.value = false
}
function move(index, by) {
  const ids = props.keys.map((one) => one.id)
  ids.splice(index + by, 0, ...ids.splice(index, 1))
  return order(ids)
}

function itemsOf(one, index) {
  const { provider, providers } = props
  const own = one.source !== "env"
  return [providers.onHost && { id: "look", label: t("settings.providers.look"), run: () => providers.test(provider, one.id) }, index > 0 && { id: "first", label: t("keys.useFirst"), run: () => order([one.id]) }, own && { id: "rename", label: t("keys.rename"), run: () => names[one.id]?.begin() }, own && { id: "change", label: t("settings.providers.changeKey"), run: () => providers.editKey(provider, one.id) }, { id: "delete", label: t(own ? "settings.keys.delete" : "keys.leaveOut"), run: () => remove(one, own) }].filter(Boolean)
}

async function remove(one, own) {
  if (own) {
    const asked = t("settings.keys.deleteConfirm", { provider: `${props.title} · ${nameOf(one)}` })
    try {
      await ElMessageBox.confirm(asked, { type: "warning", confirmButtonText: t("common.delete"), cancelButtonText: t("common.cancel") })
    } catch {
      return
    }
  }
  await props.providers.deleteKey(props.provider, one.id)
}
</script>
