import { defineStore } from "pinia"
import { computed, ref } from "vue"

import { givenAPI } from "@/features/accounts/giving/givenApi"

/**
 * Copies between the accounts of a server: who else there is, what the user was given, and
 * `asking`, the thing the user is about to give, which opens the dialog. Without accounts,
 * or without anybody else, `possible` is false and nothing of it is shown.
 */
export const useGivenStore = defineStore("given", () => {
  const people = ref([])
  const given = ref([])
  const asking = ref(null)
  let generation = 0

  const possible = computed(() => people.value.length > 0)

  async function loadPeople() {
    const mine = generation
    const found = await givenAPI.people()
    if (mine === generation) people.value = found
  }

  async function loadGiven() {
    const mine = generation
    const found = await givenAPI.list()
    if (mine === generation) given.value = found
  }

  /** Forget what belongs to another account or server. */
  function reset() {
    generation++
    people.value = []
    given.value = []
    asking.value = null
  }

  /**
   * Ask whom to give `what`: `{kind, title, look, give}`, where `look()` names
   * what comes from outside the working folder and `give(name)` gives it and answers
   * `{to, left, pictures, away}`, how the person is called and what the copy goes without.
   */
  function ask(what) {
    asking.value = what
  }

  async function seen(ids) {
    given.value = given.value.map((one) => (ids.includes(one.id) ? { ...one, seen: true } : one))
    await givenAPI.seen(ids)
  }

  return { people, given, asking, possible, loadPeople, loadGiven, reset, ask, seen }
})
