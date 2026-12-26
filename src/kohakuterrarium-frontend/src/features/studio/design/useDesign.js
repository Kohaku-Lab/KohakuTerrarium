/** The creature that is designed, for all parts of its page. */

import { computed, inject, provide, ref, shallowRef, watch } from "vue"

import { useUnits } from "@/features/studio/design/changes/useUnits"
import { madeOf } from "@/features/studio/design/creature/madeOf"
import { readSkill } from "@/features/studio/design/creature/skillText"
import { skillFile, skillOf } from "@/features/studio/design/kinds"
import { withDraft } from "@/features/studio/raise/anatomy/draft"
import { keyOf } from "@/features/studio/raise/address"
import { leavePart, takePart } from "@/features/studio/raise/openPart"
import { raiseAPI } from "@/features/studio/store/api"
import { useStudioCatalogStore } from "@/features/studio/store/catalog"
import { useStudioCreatureStore } from "@/features/studio/store/creature"
import { useI18n } from "@/platform/i18n/i18n"
import { useServerChanged } from "@/platform/ws/serverChanges/useServerChanged"

const DESIGN = Symbol("design")

export const useDesign = () => inject(DESIGN)

/**
 * `name()` is what `raiseAPI` calls what is raised, `folder()` the folder of the creature that is
 * open, "" for none, and `raised` what `useRaised` returns. `team` is that of `useTeam`.
 */
export function provideDesign({ name, folder = name, raised, team = null }) {
  const { t, describe } = useI18n()
  const creature = useStudioCreatureStore()
  const catalog = useStudioCatalogStore()

  const effective = computed(() =>
    withDraft(creature.effective, creature.saved?.config, creature.draft?.config),
  )
  const units = useUnits({
    name,
    beforeId: () => raised.state.value?.before || "",
    busy: () => !!raised.state.value?.keeper?.busy,
    save: raised.save,
  })

  // ── its skills ──

  /** Those of the user, the project and packages, as the server knows them; null before that. */
  const others = shallowRef(null)
  async function readSkills() {
    if (!creature.saved) return
    const of = folder()
    try {
      const found = await raiseAPI.skills(name())
      if (of === folder()) others.value = found.filter((one) => one.origin !== "creature")
    } catch {
      // Its own are known all the same.
      others.value ||= []
    }
  }
  watch(() => creature.saved, readSkills, { immediate: true })
  useServerChanged(["settings", "packages"], () => {
    if (catalog.loaded) void catalog.fetchAll()
    void readSkills()
  })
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

  /**
   * What `raiseAPI` calls the creature that is open: another object, with another `id`, for
   * another creature, and the same one while it goes on under another name.
   */
  const place = shallowRef({ id: 0, at: name() })
  const opened = ref(takePart(folder()))
  watch(opened, (id) => leavePart(folder(), id))
  watch(
    [folder, () => JSON.stringify(name())],
    ([now], [before]) => {
      if (now === before || (now && creature.name === now)) return void (place.value.at = name())
      place.value = { id: place.value.id + 1, at: name() }
      opened.value = ""
    },
    { flush: "sync" },
  )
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
  const shown = () => {
    const { kind, name: id } = part.value || {}
    const member = name()?.member
    return [member && `the creature ${member}`, kind && `${kind.replace(/s$/, "")} ${id}`]
      .filter(Boolean)
      .join(", ")
  }
  watch(
    [shown, () => keyOf(name())],
    ([what]) => void raiseAPI.show(name(), what).catch(() => {}),
    { immediate: true },
  )

  const design = {
    name,
    place,
    raised,
    /** Who it is raised together with; null for a creature by itself. */
    team,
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
