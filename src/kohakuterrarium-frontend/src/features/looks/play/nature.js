/** How each of KT's own looks moves when nothing happens: the moves of `moves.js` she likes, a favourite more than once. */

const NATURES = {
  aquamarine: ["sway", "sway", "tilt", "peek"],
  "black-jade": ["nod", "tilt", "look"],
  celestite: ["shiver", "look", "tilt"],
  coral: ["bob", "tilt", "sway", "perk"],
  fluorite: ["look", "peek", "peek", "bob"],
  iolite: ["tilt", "tilt", "look", "doze"],
  jade: ["nod", "sway", "stretch"],
  kohaku: ["perk", "peek", "tilt", "sway"],
  kt: ["look", "nod", "stretch"],
  lapis: ["sway", "nod", "doze"],
  "moss-agate": ["sway", "doze", "nod"],
  obsidian: ["shiver", "look", "stretch"],
  onyx: ["peek", "peek", "sway", "shiver"],
  opal: ["tilt", "sway", "perk"],
  rubellite: ["tilt", "stretch", "look"],
  sapphire: ["bob", "look", "perk", "nod"],
  shell: ["peek", "peek", "shiver", "tilt"],
  sunstone: ["stretch", "stretch", "bob", "sway"],
  taaffeite: ["bob", "sway", "perk", "tilt"],
}
const PLAIN = ["nod", "tilt", "sway", "look"]

export const natureOf = (id) => NATURES[id] || PLAIN
