/**
 * What the search field of the shell shows: with nothing typed the few things one goes to, on
 * a KT where nothing has happened yet the first steps, and otherwise all that answers, in
 * groups, sessions and pearls last. A leading sign asks for one kind only: `>` commands,
 * `#` sessions, `@` Gems, `/` settings and pages.
 */

import { computed, watch } from "vue"

import { useServerStartStore } from "@/features/settings/startup/serverStart"
import { openTutorial } from "@/features/setup/sessions"
import { connectModel, loadSetup, setup, wasFine } from "@/features/setup/state"
import { answers } from "@/features/shell/palette/find/match"
import { usePlaces } from "@/features/shell/palette/find/places"
import { sectionEntries } from "@/features/shell/palette/find/sections"
import { useFoundPearls } from "@/features/shell/palette/find/useFoundPearls"
import { useFoundSessions } from "@/features/shell/palette/find/useFoundSessions"
import { usePaletteStore } from "@/features/shell/palette/palette"
import { setAppMode } from "@/features/shell/rail/useAppMode"
import { useI18n, wordsOf } from "@/platform/i18n/i18n"

const KINDS = {
  ">": ["commands"],
  "#": ["sessions"],
  "@": ["gems"],
  "/": ["settings", "pages"],
}

/** What was typed as `{ kinds, text }`; `kinds` is null for all of them. */
export function parse(query) {
  const typed = query.trim()
  const kinds = KINDS[typed[0]] || null
  return { kinds, text: kinds ? typed.slice(1).trim() : typed }
}

/** `startSession` opens the dialog for a new one. */
export function useFinds(startSession) {
  const palette = usePaletteStore()
  const { t, locale } = useI18n()
  const places = usePlaces()
  const serverStart = useServerStartStore()
  const asked = computed(() => parse(palette.query))
  const wants = (kind) => !asked.value.kinds || asked.value.kinds.includes(kind)
  const sessions = useFoundSessions(
    () => palette.open,
    () => (wants("sessions") ? asked.value.text : ""),
  )
  const pearls = useFoundPearls(
    () => palette.open,
    () => (asked.value.kinds ? "" : asked.value.text),
  )

  watch(
    () => palette.open,
    (open) => {
      if (!open) return
      void places.load()
      serverStart.follow()
      if (!setup.view && !wasFine()) void loadSetup()
    },
    { immediate: true },
  )

  const step = (id, icon, label, run) => ({
    id: `step:${id}`,
    icon,
    label,
    description: t(`find.about.${id}`),
    words: wordsOf(locale.value, `find.words.${id}`),
    run,
  })
  const start = computed(() =>
    step("newSession", "i-carbon-add-large", t("lab.new.title"), startSession),
  )
  const learn = computed(() =>
    step("tutorial", "i-carbon-education", t("find.tutorial"), () => {
      setAppMode("terrarium")
      return openTutorial({ demo: !setup.view?.connected })
    }),
  )
  /** The way to a model, for the one who may set one up and has none. */
  const connect = computed(() =>
    setup.view?.audience === "owner" && !setup.view.connected
      ? [
          {
            id: "step:connect",
            icon: "i-carbon-connect",
            label: t("setup.connect"),
            description: t("setup.notConnected"),
            words: wordsOf(locale.value, "find.words.connect"),
            run: () => {
              setAppMode("terrarium")
              connectModel()
            },
          },
        ]
      : [],
  )
  const commands = computed(() => [
    start.value,
    learn.value,
    places.invite.value,
    ...palette.commands.map((command) => ({
      ...command,
      words: command.keywords,
      run: command.handler,
    })),
  ])

  const group = (id, title, entries) => ({ id, title, entries })
  const titled = {
    gems: () => group("gems", "Gems", places.gems.value),
    pages: () => group("pages", t("find.group.pages"), places.pages.value),
    settings: () => group("settings", t("common.settings"), sectionEntries(t, locale.value)),
    commands: () => group("commands", t("find.group.commands"), commands.value),
  }

  /** Before anything is typed. */
  function atRest() {
    const { kinds } = asked.value
    if (kinds?.includes("sessions"))
      return [group("sessions", t("find.group.recent"), sessions.recent.value)]
    if (kinds) return kinds.map((kind) => titled[kind]())
    if (sessions.none.value && !places.hasGem.value)
      return [
        group("first", t("find.group.first"), [
          ...connect.value,
          start.value,
          learn.value,
          ...places.gems.value,
        ]),
        titled.pages(),
      ]
    return [
      group("first", t("find.group.first"), connect.value),
      group("sessions", t("find.group.recent"), sessions.recent.value),
      group("gems", "Gems", places.gems.value.slice(0, -1)),
      titled.pages(),
      titled.commands(),
    ]
  }

  const groups = computed(() => {
    const { text } = asked.value
    // What is on top depends on the server's answer, and must not move under a finger.
    if (!text) return sessions.known.value ? atRest().filter((one) => one.entries.length) : []
    const here = ["gems", "pages", "settings", "commands"].filter(wants)
    const connects = connect.value.length
      ? [group("first", t("find.group.first"), connect.value)]
      : []
    const found = wants("sessions") ? sessions.found.value : []
    // They stand below the sessions, which would push them down when they come later.
    const made = sessions.looking.value ? [] : pearls.found.value
    const all = [
      ...answers([...connects, ...here.map((kind) => titled[kind]())], text),
      group("sessions", t("find.group.sessions"), found),
      group("pearls", t("pearl.list.title"), made),
    ]
    return all.filter((one) => one.entries.length)
  })

  return {
    groups,
    looking: computed(() => {
      if (!asked.value.text) return !sessions.known.value
      const more = sessions.reading.value && !sessions.found.value.length
      return sessions.looking.value || pearls.looking.value || more
    }),
    failed: computed(() => sessions.failed.value || pearls.failed.value),
  }
}
