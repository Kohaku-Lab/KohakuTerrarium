/** The places creatures can work at besides the machines of KT. */

import { defineStore } from "pinia"

import { labelPlace } from "@/platform/api/placeNode"
import { placesAPI } from "@/state/places/placesApi"
import { tablesAge } from "@/platform/ws/serverChanges/tables"

export const CALLED = "called:"

export const usePlacesStore = defineStore("places", {
  state: () => ({
    places: [],
    callers: [],
    image: "",
    mayChange: false,
    /** Whether the user may open a place to accounts with limits. */
    mayOpen: false,
    known: false,
    /** The age of the server's tables when it was asked for. */
    askedAge: -1,
    error: null,
    /** Somebody went to open an address of KT so that a machine can call it. */
    needsAddress: false,
  }),
  getters: {
    /**
     * Everything to choose from: `{id, name, kind, base, folder, saved}`. `id` is what a start
     * names, and `base` the place without its folder, by which files and projects know it.
     */
    choices: (state) => [
      ...state.places.map((one) => ({
        id: one.name,
        name: one.name,
        kind: one.kind,
        base: one.base,
        folder: one.folder,
        saved: one,
      })),
      ...state.callers
        .filter((name) => !state.places.some((one) => one.text === CALLED + name))
        .map((name) => ({
          id: CALLED + name,
          name,
          kind: "called",
          base: CALLED + name,
          folder: "",
          saved: null,
        })),
    ],
    /** The choice that `place` means, an id or a base; undefined for one that is not in the list. */
    choiceOf() {
      return (place) =>
        this.choices.find((one) => one.id === place) ||
        this.choices.find((one) => one.base === place)
    },
  },
  actions: {
    async refresh() {
      this.askedAge = tablesAge.value
      try {
        const told = await placesAPI.list()
        this.places = told.places || []
        this.callers = told.callers || []
        this.image = told.image || ""
        this.mayChange = !!told.may_change
        this.mayOpen = !!told.may_open
        this.error = null
        for (const one of this.choices) labelPlace(one.base, one.name)
      } catch (error) {
        this.error = error
      } finally {
        this.known = true
      }
    },
    /** The names of the places, asked once until the server's tables change. */
    learn() {
      if (!this.known || this.askedAge !== tablesAge.value) this.refresh()
    },
    async save(place, was = "") {
      const saved = await placesAPI.save(place, was)
      await this.refresh()
      return saved
    },
    async remove(name, options) {
      await placesAPI.remove(name, options)
      await this.refresh()
    },
    async letGo(name) {
      await placesAPI.letGo(name)
      await this.refresh()
    },
  },
})

/** The place `id`, a name or a base, with a folder there, as it is written. */
export function placeText(id, folder = "") {
  if (!id || !folder) return id || ""
  return id.startsWith("ssh://") ? `${id}/${folder.replace(/^\//, "")}` : `${id}:${folder}`
}
