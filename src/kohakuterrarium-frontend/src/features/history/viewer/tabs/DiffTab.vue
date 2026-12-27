<template>
  <div class="h-full min-h-0 overflow-hidden flex flex-col gap-3 p-4 tight:px-0">
    <!-- Picker row -->
    <div class="flex flex-wrap items-center gap-2 kt-text-caption">
      <span class="text-warm-400">{{ t("sessionViewer.diff.pickOther") }}:</span>
      <el-select v-model="otherName" :aria-label="t('sessionViewer.diff.pickOther')" filterable remote :remote-method="find" size="small" :placeholder="t('sessionViewer.diff.pickOther')" :loading="listLoading" class="flex-1 min-w-56 max-w-md" data-test="diff-other" @visible-change="(open) => open && find('')">
        <el-option-group v-for="group in choices" :key="group.title" :label="group.title">
          <el-option v-for="s in group.sessions" :key="s.name" :value="s.name" :label="s.label">
            <span class="flex items-baseline gap-3"
              ><span class="flex-1 min-w-0 truncate">{{ s.label }}</span
              ><span class="shrink-0 kt-text-caption text-warm-500">{{ s.when }}</span></span
            >
          </el-option>
        </el-option-group>
      </el-select>
      <span v-if="agents.length > 1" class="text-warm-400 ml-2">{{ t("sessionViewer.diff.agent") }}:</span>
      <el-select v-if="agents.length > 1" v-model="agent" size="small" clearable style="width: 140px">
        <el-option v-for="a in agents" :key="a" :value="a" :label="detail.labelOf(a)" />
      </el-select>
      <el-button size="small" type="primary" :loading="loading" :disabled="!otherName" @click="run">{{ t("sessionViewer.diff.run") }}</el-button>
    </div>

    <!-- Body -->
    <div class="flex-1 min-h-0 overflow-y-auto">
      <div v-if="error" class="card p-4 text-coral-shadow dark:text-coral-light kt-text-body">{{ error }}</div>
      <div v-else-if="loading" class="card p-4 text-secondary kt-text-body">{{ t("sessionViewer.diff.loading") }}</div>
      <div v-else-if="!result" class="card p-4 text-secondary kt-text-body">{{ t("sessionViewer.diff.empty") }}</div>

      <div v-else class="flex flex-col gap-3">
        <!-- Summary -->
        <div class="card p-3 grid grid-cols-4 tight:grid-cols-2 gap-3 kt-text-caption">
          <Stat :label="t('sessionViewer.diff.shared')" :value="String(result.shared_prefix_length)" />
          <Stat :label="shownName" :value="t('sessionViewer.diff.messages', { n: result.a.total_messages })" />
          <Stat :label="otherLabel" :value="t('sessionViewer.diff.messages', { n: result.b.total_messages })" />
          <Stat :label="t('sessionViewer.diff.changed')" :value="result.identical ? '0' : `${result.a_only.length}+${result.b_only.length}`" />
        </div>

        <div v-if="result.identical" class="card p-4 text-secondary kt-text-body">{{ t("sessionViewer.diff.identical") }}</div>

        <!-- A only -->
        <div v-if="result.a_only.length" class="card p-3 flex flex-col gap-2">
          <div class="kt-text-micro uppercase tracking-wider text-aquamarine">
            {{ t("sessionViewer.diff.added") }} <span class="text-warm-400">({{ shownName }})</span>
          </div>
          <DiffList :rows="result.a_only" tone="add" />
        </div>

        <!-- B only -->
        <div v-if="result.b_only.length" class="card p-3 flex flex-col gap-2">
          <div class="kt-text-micro uppercase tracking-wider text-coral-shadow dark:text-coral-light">
            {{ t("sessionViewer.diff.removed") }} <span class="text-warm-400">({{ otherLabel }})</span>
          </div>
          <DiffList :rows="result.b_only" tone="remove" />
        </div>
      </div>
    </div>
  </div>
</template>

<script setup>
import { computed, h, inject, ref, unref, watch } from "vue"

import { plainLine } from "@/state/message/plainText"
import { historyRow, whenLabel } from "@/state/sessions/saved/historyRows"
import { useKept } from "@/state/sessions/saved/kept"
import { useSessionDetailStore } from "@/state/sessions/saved/sessionDetail"
import { SAVED_SESSION_TITLE } from "@/state/sessions/names/useSavedSessionTitle"
import { sessionAPI } from "@/platform/api/api"
import { useI18n } from "@/platform/i18n/i18n"

const { t } = useI18n()
const detail = useSessionDetailStore()

const otherName = ref("")
const agent = ref("")
const sessionsList = ref([])
const listLoading = ref(false)
const loading = ref(false)
const error = ref("")
const result = ref(null)
// The name of the compared one stays when the list no longer has it.
const otherLabel = ref("")
useKept(detail, "diff", { otherName, otherLabel, agent, sessionsList, result })

const agents = computed(() => detail.agents || [])
const title = inject(SAVED_SESSION_TITLE, "")
const shownName = computed(() => unref(title) || detail.name)
const typed = ref("")

/** What this session was forked from and its own forks: most often the one to compare with. */
const related = computed(() =>
  (detail.tree?.nodes || [])
    .filter((node) => node.name && (node.is_parent_stub || node.is_child_stub))
    .map((node) => {
      const at = node.fork_turn == null ? "" : t("sessionViewer.tree.atTurn", { n: node.fork_turn })
      const parent = Boolean(node.is_parent_stub)
      return { name: node.name, label: plainLine(node.title) || node.label || node.name, when: parent ? t("sessionViewer.tree.parent") : at, kind: parent ? "parent" : "child" }
    }),
)
const choices = computed(() => {
  const wanted = typed.value.toLowerCase()
  const near = related.value.filter((one) => one.label.toLowerCase().includes(wanted))
  const shown = new Set([detail.name, ...near.map((one) => one.name)])
  return [
    { title: t("sessionViewer.tree.parent"), sessions: near.filter((one) => one.kind === "parent") },
    { title: t("sessionViewer.tree.child"), sessions: near.filter((one) => one.kind === "child") },
    { title: t("sessionViewer.diff.others"), sessions: sessionsList.value.filter((one) => !shown.has(one.name)) },
  ].filter((group) => group.sessions.length)
})
watch(otherName, (name) => {
  const all = choices.value.flatMap((group) => group.sessions)
  const one = all.find((one) => one.name === name)
  // A fork is often called as what it was forked from.
  otherLabel.value = one ? [one.when, one.label].filter(Boolean).join(" · ") : name
})

let asked = 0
async function find(words) {
  const mine = ++asked
  typed.value = words.trim()
  listLoading.value = true
  try {
    const data = await sessionAPI.list({ limit: 50, search: typed.value })
    if (mine !== asked) return
    sessionsList.value = (data.sessions || []).filter((s) => !s.damage).map((s) => ({ name: s.name, label: historyRow(s).label, when: whenLabel(s.last_active, t) }))
  } catch (e) {
    if (mine === asked) error.value = `${t("sessionViewer.diff.failed")}: ${e?.message || e}`
  } finally {
    if (mine === asked) listLoading.value = false
  }
}

async function run() {
  if (!detail.name || !otherName.value) return
  loading.value = true
  error.value = ""
  result.value = null
  try {
    result.value = await sessionAPI.getDiff(detail.name, otherName.value, agent.value || null)
  } catch (e) {
    error.value = `${t("sessionViewer.diff.failed")}: ${e?.message || e}`
  } finally {
    loading.value = false
  }
}

watch(
  () => detail.name,
  () => {
    result.value = null
    error.value = ""
    otherName.value = ""
  },
)
// A fork is compared with what it was forked from, and a session with its only fork.
watch(
  related,
  (near) => {
    const first = near.find((one) => one.kind === "parent") || (near.length === 1 ? near[0] : null)
    if (otherName.value || !first) return
    otherName.value = first.name
    run()
  },
  { immediate: true },
)

const Stat = (props) => {
  return h("div", { class: "flex flex-col gap-0.5" }, [h("span", { class: "kt-text-micro uppercase tracking-wider text-warm-400 truncate" }, props.label), h("span", { class: "font-medium text-warm-700 dark:text-warm-300 truncate" }, String(props.value ?? "—"))])
}
Stat.props = ["label", "value"]

const DiffList = (props) => {
  const tone = props.tone === "add" ? "border-l-aquamarine bg-aquamarine/5" : "border-l-coral bg-coral/5"
  return h(
    "div",
    { class: "flex flex-col gap-1" },
    props.rows.map((r, i) =>
      h(
        "div",
        {
          key: i,
          class: `kt-text-caption px-2 py-1.5 border-l-2 ${tone} flex items-start gap-2`,
        },
        [
          h("span", { class: "font-mono text-warm-500 w-16 shrink-0" }, r.role || "-"),
          h(
            "span",
            {
              class: "flex-1 min-w-0 text-warm-700 dark:text-warm-300 whitespace-pre-wrap break-words",
            },
            r.content_preview || (r.has_tool_calls ? "[tool calls]" : ""),
          ),
        ],
      ),
    ),
  )
}
DiffList.props = ["rows", "tone"]
</script>
