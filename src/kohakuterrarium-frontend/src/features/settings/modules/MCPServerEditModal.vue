<template>
  <el-dialog v-model="visible" :title="t('settings.mcp.editTitle', { name: server?.name || '' })" width="560px" @close="onClose">
    <div v-if="server" class="space-y-3 kt-text-body">
      <div>
        <label class="kt-text-body text-warm-400 block mb-1">{{ t("settings.mcp.name") }}</label>
        <el-input :aria-label="t('settings.mcp.name')" :model-value="server.name" size="small" disabled />
        <p class="kt-text-caption text-warm-400 mt-1">{{ t("settings.mcp.nameImmutable") }}</p>
      </div>

      <div>
        <label class="kt-text-body text-warm-400 block mb-1">{{ t("settings.mcp.transport") }}</label>
        <el-select :aria-label="t('settings.mcp.transport')" v-model="form.transport" size="small" class="w-full">
          <el-option v-for="option in transportOptions" :key="option.value" :value="option.value" :label="t(option.labelKey)" />
        </el-select>
        <p class="kt-text-caption text-warm-400 mt-1" data-test="mcp-transport-hint">{{ t(transportOption(form.transport).hintKey) }}</p>
      </div>

      <template v-if="form.transport === 'stdio'">
        <div>
          <label class="kt-text-body text-warm-400 block mb-1">{{ t("settings.mcp.command") }}</label>
          <el-input :aria-label="t('settings.mcp.command')" v-model="form.command" size="small" placeholder="npx" />
        </div>
        <div>
          <label class="kt-text-body text-warm-400 block mb-1">{{ t("settings.mcp.args") }}</label>
          <el-input :aria-label="t('settings.mcp.args')" v-model="form.argsStr" size="small" placeholder="-y @modelcontextprotocol/server-filesystem ./" />
          <p class="kt-text-caption text-warm-400 mt-1">{{ t("settings.mcp.argsHint") }}</p>
        </div>
        <div>
          <label class="kt-text-body text-warm-400 block mb-1">{{ t("settings.mcp.env") }}</label>
          <el-input :aria-label="t('settings.mcp.env')" v-model="form.envStr" size="small" type="textarea" :autosize="{ minRows: 3, maxRows: 12 }" placeholder="KEY=value" />
          <p class="kt-text-caption text-warm-400 mt-1">{{ t("settings.mcp.envHint") }}</p>
        </div>
        <div>
          <label class="kt-text-body text-warm-400 block mb-1">{{ t("settings.mcp.cwd") }}</label>
          <el-input :aria-label="t('settings.mcp.cwd')" v-model="form.cwd" size="small" data-test="mcp-cwd" />
          <p class="kt-text-caption text-warm-400 mt-1">{{ t("settings.mcp.cwdHint") }}</p>
        </div>
      </template>

      <template v-else>
        <div>
          <label class="kt-text-body text-warm-400 block mb-1">{{ t("settings.mcp.url") }}</label>
          <el-input :aria-label="t('settings.mcp.url')" v-model="form.url" size="small" placeholder="https://mcp.example.com/mcp" data-test="mcp-url" />
        </div>
        <div>
          <label class="kt-text-body text-warm-400 block mb-1">{{ t("settings.mcp.headers") }}</label>
          <el-input :aria-label="t('settings.mcp.headers')" v-model="form.headersStr" size="small" type="textarea" :autosize="{ minRows: 2, maxRows: 8 }" placeholder="Authorization: Bearer ..." />
          <p class="kt-text-caption text-warm-400 mt-1">{{ t("settings.mcp.headersHint") }}</p>
        </div>
      </template>

      <div>
        <label class="kt-text-body text-warm-400 block mb-1">{{ t("settings.mcp.connectTimeout") }}</label>
        <NumberInput :aria-label="t('settings.mcp.connectTimeout')" v-model="form.connectTimeout" size="small" :min="0" :step="1" :controls="false" :placeholder="t('settings.mcp.connectTimeoutPlaceholder')" />
        <p class="kt-text-caption text-warm-400 mt-1">{{ t("settings.mcp.connectTimeoutHint") }}</p>
      </div>

      <!-- Test connection block -->
      <div class="pt-2 border-t border-warm-200 dark:border-warm-700">
        <div class="flex items-center gap-2">
          <el-button size="small" :loading="testing" plain @click="testConnection">
            <span class="i-carbon-flash mr-1" />
            {{ t("settings.mcp.testConnection") }}
          </el-button>
        </div>
        <McpTry v-if="testResult" class="mt-2" :result="testResult" :program="form.transport === 'stdio'" />
      </div>

      <!-- Usage block -->
      <div v-if="node === '_host'" class="pt-2 border-t border-warm-200 dark:border-warm-700">
        <div class="flex items-center justify-between">
          <span class="kt-text-caption text-warm-700 dark:text-warm-300 font-medium">
            {{ t("settings.mcp.usedByN", { n: usage.length }) }}
          </span>
          <el-button size="small" plain :loading="loadingUsage" @click="loadUsage">
            <span class="i-carbon-renew mr-1" />
            {{ t("common.refresh") }}
          </el-button>
        </div>
        <ul v-if="usage.length" class="list-none mt-2 space-y-1 kt-text-caption font-mono">
          <li v-for="u in usage" :key="u.path" class="flex items-center gap-1 text-warm-500">
            <span v-if="u.kind === 'creature'" class="i-carbon-bot shrink-0" />
            <span v-else class="i-carbon-network-4 shrink-0" />
            <span class="max-w-[50%] shrink-0 truncate">{{ u.name }}</span
            ><PathText class="text-warm-400" :path="u.path" />
          </li>
        </ul>
        <p v-else-if="!loadingUsage" class="mt-2 kt-text-caption text-warm-400">{{ t("settings.mcp.usageNone") }}</p>
      </div>
    </div>

    <template #footer>
      <div v-if="newer" class="mb-3 flex items-center gap-2 text-left px-3 py-1.5 rounded-md kt-text-caption bg-amber/10 text-amber-shadow dark:text-amber-light" role="alert" data-test="mcp-newer">
        <span class="i-carbon-warning-alt shrink-0" />
        <span class="flex-1 min-w-0">{{ t("settings.mcp.newer") }}</span>
        <button class="shrink-0 hover:underline" data-test="mcp-load-newer" @click="reset(newer)">{{ t("settings.mcp.loadNewer") }}</button>
      </div>
      <el-button @click="visible = false">{{ t("common.cancel") }}</el-button>
      <el-button type="primary" :loading="saving" @click="save">{{ t("common.save") }}</el-button>
    </template>
  </el-dialog>
</template>

<script setup>
import { computed, reactive, ref, watch } from "vue"
import { ElMessage } from "element-plus"

import PathText from "@/design/PathText.vue"
import NumberInput from "@/design/form/NumberInput.vue"
import McpTry from "@/features/settings/mcp/McpTry.vue"
import { settingsAPI } from "@/platform/api/api"
import { useI18n } from "@/platform/i18n/i18n"
import { argsOf, argsText } from "@/features/settings/modules/commandArgs"
import { MCP_TRANSPORT_OPTIONS, transportChoice, transportOption } from "@/features/settings/modules/mcpTransports"

const props = defineProps({
  modelValue: { type: Boolean, default: false },
  server: { type: Object, default: null },
  /** The machine the server is saved on. */
  node: { type: String, default: "_host" },
})
const emit = defineEmits(["update:modelValue", "saved"])
const { t } = useI18n()

const visible = computed({
  get: () => props.modelValue,
  set: (v) => emit("update:modelValue", v),
})

const form = reactive({
  transport: "stdio",
  command: "",
  argsStr: "",
  envStr: "",
  headersStr: "",
  url: "",
  cwd: "",
  connectTimeout: null,
})

const transportOptions = MCP_TRANSPORT_OPTIONS
// Seconds a program has for its first start, and a little more.
const FIRST_START = 185
const saving = ref(false)
const testing = ref(false)
const testResult = ref(null)
const usage = ref([])
const loadingUsage = ref(false)

function envObjectToStr(env) {
  if (!env || typeof env !== "object") return ""
  return Object.entries(env)
    .map(([k, v]) => `${k}=${v}`)
    .join("\n")
}

function envStrToObject(text) {
  const out = {}
  for (const line of String(text || "").split(/\r?\n/)) {
    const trimmed = line.trim()
    if (!trimmed || trimmed.startsWith("#")) continue
    const eq = trimmed.indexOf("=")
    if (eq <= 0) continue
    out[trimmed.slice(0, eq).trim()] = trimmed.slice(eq + 1)
  }
  return out
}

function headersObjectToStr(headers) {
  if (!headers || typeof headers !== "object") return ""
  return Object.entries(headers)
    .map(([k, v]) => `${k}: ${v}`)
    .join("\n")
}

function headersStrToObject(text) {
  const out = {}
  for (const line of String(text || "").split(/\r?\n/)) {
    const trimmed = line.trim()
    if (!trimmed || trimmed.startsWith("#")) continue
    const colon = trimmed.indexOf(":")
    if (colon <= 0) continue
    out[trimmed.slice(0, colon).trim()] = trimmed.slice(colon + 1).trim()
  }
  return out
}

// The row the form was made from, and the server as another window saved it meanwhile.
const basedOn = ref(null)
const newer = ref(null)

function reset(srv) {
  if (!srv) return
  basedOn.value = srv
  newer.value = null
  form.transport = transportChoice(srv.transport)
  form.command = srv.command || ""
  form.argsStr = argsText(srv.args)
  form.envStr = envObjectToStr(srv.env)
  form.headersStr = headersObjectToStr(srv.headers)
  form.url = srv.url || ""
  form.cwd = srv.cwd || ""
  form.connectTimeout = srv.connect_timeout ?? null
  testResult.value = null
  usage.value = []
}

watch(
  () => [visible.value, props.server],
  ([v, srv]) => {
    if (v && srv) {
      reset(srv)
      loadUsage()
    }
  },
  { immediate: true },
)

/** The server as the form shows it. */
function changes() {
  const stdio = form.transport === "stdio"
  return {
    transport: form.transport,
    command: stdio ? form.command : "",
    args: stdio ? argsOf(form.argsStr) : [],
    env: stdio ? envStrToObject(form.envStr) : {},
    cwd: stdio ? form.cwd : "",
    url: stdio ? "" : form.url,
    headers: stdio ? {} : headersStrToObject(form.headersStr),
    connect_timeout: form.connectTimeout || null,
  }
}

async function save() {
  if (!props.server) return
  saving.value = true
  try {
    const patch = { ...changes(), based_on: newer.value || basedOn.value }
    await settingsAPI.patchMCP(props.server.name, patch, props.node)
    ElMessage.success(t("settings.mcp.saved", { name: props.server.name }))
    emit("saved", { name: props.server.name })
    visible.value = false
  } catch (err) {
    if (err?.response?.status !== 409 || !(await readNewer())) ElMessage.error(err?.response?.data?.detail || t("settings.mcp.saveFailed"))
  } finally {
    saving.value = false
  }
}

/** Read the server as it is now; false when it cannot be read. */
async function readNewer() {
  const { servers = [] } = await settingsAPI.listMCP(props.node).catch(() => ({}))
  newer.value = servers.find((one) => one.name === props.server.name) || null
  return !!newer.value
}

async function testConnection() {
  if (!props.server) return
  testing.value = true
  testResult.value = { busy: true }
  try {
    const seconds = Math.max(props.server.probe_timeout || 0, form.connectTimeout ? form.connectTimeout + 5 : FIRST_START)
    testResult.value = await settingsAPI.testMCP(props.server.name, seconds, { node: props.node, changes: changes() })
  } catch (err) {
    testResult.value = {
      ok: false,
      error: err?.response?.data?.detail || err.message || "test failed",
    }
  } finally {
    testing.value = false
  }
}

async function loadUsage() {
  if (!props.server) return
  loadingUsage.value = true
  try {
    usage.value = await settingsAPI.mcpUsage(props.server.name)
  } catch {
    usage.value = []
  } finally {
    loadingUsage.value = false
  }
}

function onClose() {
  testResult.value = null
}
</script>
