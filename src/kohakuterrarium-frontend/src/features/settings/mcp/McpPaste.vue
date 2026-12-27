<template>
  <div class="flex flex-col gap-2">
    <label :class="LABEL" for="mcp-paste">{{ t("settings.mcp.paste") }}</label>
    <el-input id="mcp-paste" v-model="text" data-control="mcp.paste" type="textarea" class="font-mono" :autosize="{ minRows: 3, maxRows: 14 }" :placeholder="EXAMPLE" spellcheck="false" />
    <p v-if="wrong" class="m-0 kt-text-caption text-coral whitespace-pre-line" role="alert" data-test="mcp-paste-wrong">{{ wrong }}</p>
    <template v-if="found && blanks.length">
      <p class="m-0 kt-text-body text-warm-600 dark:text-warm-300">{{ t("settings.mcp.blanks") }}</p>
      <div v-for="(blank, at) in blanks" :key="at" class="flex items-center gap-2 tight:flex-col tight:items-stretch" data-test="mcp-blank">
        <label class="kt-text-caption text-warm-500 font-mono w-60 tight:w-auto shrink-0 break-all" :for="`mcp-blank-${at}`">{{ nameOf(blank) }}</label>
        <SecretInput v-if="blank.secret" :id="`mcp-blank-${at}`" v-model="values[at]" small revealable :placeholder="blank.value" />
        <el-input v-else :id="`mcp-blank-${at}`" v-model="values[at]" size="small" :placeholder="blank.value" />
      </div>
    </template>
    <slot v-if="text.trim()" />
    <p v-if="found && replaced.length" class="m-0 kt-text-caption text-amber-shadow dark:text-amber-light" role="status">{{ t("settings.mcp.replaces", { names: replaced.join(", ") }) }}</p>
    <div>
      <KButton variant="primary" size="sm" :disabled="busy || !text.trim()" data-control="mcp.addPasted" @click="go">{{ t("settings.mcp.addPasted") }}</KButton>
    </div>
  </div>
</template>

<script setup>
import { computed, ref, watch } from "vue"

import KButton from "@/design/ActionButton.vue"
import SecretInput from "@/design/settings/SecretInput.vue"
import { LABEL } from "@/features/accounts/hosts/fields/styles"
import { settingsAPI } from "@/platform/api/api"
import { useI18n } from "@/platform/i18n/i18n"

/** Adds the servers that the README of one gives for other programs. The slot asks for more once there is a text. */
const props = defineProps({
  /** The servers there are; one of the same name is replaced. */
  names: { type: Array, default: () => [] },
  save: { type: Function, required: true },
  /** Says what servers a text describes, and what it leaves open. */
  read: { type: Function, default: (text) => settingsAPI.readMCP(text) },
})
const { t } = useI18n()

const EXAMPLE = '{ "mcpServers": { "playwright": { "command": "npx", "args": ["@playwright/mcp@latest"] } } }'

const text = ref("")
const found = ref(null)
const values = ref([])
const wrong = ref("")
const busy = ref(false)

const blanks = computed(() => found.value?.blanks || [])
const replaced = computed(() => (found.value?.servers || []).map((one) => one.name).filter((name) => props.names.includes(name)))

watch(text, () => {
  found.value = null
  wrong.value = ""
})

const nameOf = ({ server, field, key }) => [server, field === "args" ? "" : field === "env" || field === "headers" ? key : field].filter(Boolean).join(" · ")

/** Read the text; what it leaves open or replaces is shown before it is saved. */
async function go() {
  busy.value = true
  wrong.value = ""
  try {
    if (!found.value) {
      found.value = await props.read(text.value)
      values.value = blanks.value.map(() => "")
      if (blanks.value.length || replaced.value.length) return
    }
    await props.save(filled())
    text.value = ""
  } catch (err) {
    wrong.value = err.response?.data?.detail || t("settings.mcp.addFailed")
  } finally {
    busy.value = false
  }
}

/** The servers with what was typed for each blank. */
function filled() {
  const servers = JSON.parse(JSON.stringify(found.value.servers))
  blanks.value.forEach(({ server, field, key }, at) => {
    const entry = servers.find((one) => one.name === server)
    const value = values.value[at]
    if (!value) return
    if (key === "") entry[field] = value
    else entry[field][key] = value
  })
  return servers
}
</script>
