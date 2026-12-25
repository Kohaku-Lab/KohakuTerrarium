import { defineStore } from "pinia"

/** The `names` of the saved sessions deleted last in this window, for lists that keep their own copy. */
export const useSessionDeleteStore = defineStore("sessionDelete", {
  state: () => ({ completed: null }),
})
