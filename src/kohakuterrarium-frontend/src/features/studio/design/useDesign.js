/** The creature that is designed, for all parts of its page. */

import { computed, inject, provide, ref, shallowRef, watch } from "vue"

import { useUnits } from "@/features/studio/design/changes/useUnits"
import { madeOf } from "@/features/studio/design/creature/madeOf"
import { readSkill } from "@/features/studio/design/creature/skillText"
import { skillFile, skillOf } from "@/features/studio/design/kinds"
import { withDraft } from "@/features/studio/raise/anatomy/draft"
import { leavePart, takePart } from "@/features/studio/raise/openPart"
import { raiseAPI } from "@/features/studio/store/api"
import { useStudioCatalogStore } from "@/features/studio/store/catalog"
import { useStudioCreatureStore } from "@/features/studio/store/creature"
import { useI18n } from "@/platform/i18n/i18n"

const DESIGN = Symbol("design")

export const useDesign = () => inject(DESIGN)

/** `name()` is the folder of the creature, `raised` what `useRaised` returns. */
export function provideDesign({ name, raised }) {
  const { t, describe } = useI18n()
  const creature = useStudioCreatureStore()
  const catalog = useStudioCatalogStore()

  const effective = computed(() =>
    withDraft(creature.effective, creature.saved?.config, creature.draft?.config),
  )
  const units = useUnits({
    beforeId: () => raised.state.value?.before || "",
    busy: () => !!raised.state.value?.keeper?.busy,
    save: raised.save,
  })

  // ── its skills ──

  /** Those of the user, the project and packages, as the server knows them; null before that. */
  const others = shallowRef(null)
  watch(
    () => creature.saved,
    async (saved) => {
      if (!saved) return
      const of = name()
      try {
        const found = await raiseAPI.skills(of)
        if (of === name()) others.value = found.filter((one) => one.origin !== "creature")
      } catch {
        // Its own are known all the same.
        others.value ||= []
      }
    },
    { immediate: true },
  )
  const own = computed(() =>
    Object.keys(creature.prompts)
      .filter((file) => file === skillFile(skillOf(file)))
      .map((file) => ({
        name: skillOf(file),
        origin: "creature",
        enabled: true,
        file,
        ...readSkill(creature.prompts[file]),
      })),
  )
  const skills = computed(() => [...own.value, ...(others.value || [])])

  // ── what it is made of ──

  const LOOKS_UP = {
    tools: (id) => catalog.toolByName(id),
    subagents: (id) => catalog.subagentByName(id),
    plugins: (id) => catalog.pluginByName(id),
    triggers: (id) => catalog.triggerByName(id),
  }
  /** The row of the catalog, with its description in the language of the page. */
  function find(kind, id) {
    const row = LOOKS_UP[kind]?.(id)
    return row ? { ...row, description: describe(row) } : null
  }
  const made = computed(() =>
    madeOf({
      effective: effective.value,
      config: creature.config,
      skills: skills.value,
      find,
      t,
    }),
  )

  // ── the part that is open ──

  const opened = ref(takePart(name()))
  watch(opened, (id) => leavePart(name(), id))
  const part = computed(() => {
    if (!opened.value) return null
    const [kind, ...rest] = opened.value.split(":")
    const row = Object.values(made.value)
      .flat()
      .find((one) => one.kind === kind && one.name === rest.join(":"))
    return row || null
  })
  /** Whether the part that is opened is to be given the sentence it lacks. */
  const saying = ref(false)
  function open({ kind, name: id, about = "-" }) {
    saying.value = !about
    opened.value = `${kind}:${id}`
  }
  const close = () => (opened.value = "")
  // The keeper hears of it with the next message.
  watch(
    () => part.value && `${part.value.kind.replace(/s$/, "")} ${part.value.name}`,
    (what) => void raiseAPI.show(name(), what || "").catch(() => {}),
    { immediate: true },
  )

  const design = {
    name,
    raised,
    creature,
    effective,
    units,
    skills,
    find,
    made,
    part,
    open,
    close,
    saying,
    /** Begin a sentence to the keeper, which the user ends. */
    tell: raised.tellKeeper,
    /** What the page calls the creature. */
    title: raised.title,
  }
  provide(DESIGN, design)
  return design
}
