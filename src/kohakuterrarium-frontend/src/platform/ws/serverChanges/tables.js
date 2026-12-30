import { readonly, ref } from "vue"

const age = ref(0)

/**
 * Another number once the settings or packages of the server changed, or another run of it
 * answers. What a module keeps of the server's tables beyond the component that asked
 * remembers the number it was read at: with an older one it is shown until the new answer
 * is there, and read again only where it is shown.
 */
export const tablesAge = readonly(age)

export function outdateTables() {
  age.value++
}
