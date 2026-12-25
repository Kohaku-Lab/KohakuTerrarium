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

/** The ms of a breath of each: quick ones and calm ones. */
const BREATHS = {
  aquamarine: 4300,
  "black-jade": 4600,
  celestite: 3400,
  coral: 3100,
  fluorite: 3200,
  iolite: 4800,
  jade: 4400,
  kohaku: 3300,
  kt: 3700,
  lapis: 4700,
  "moss-agate": 5200,
  obsidian: 4100,
  onyx: 5000,
  opal: 3600,
  rubellite: 3000,
  sapphire: 3500,
  shell: 3900,
  sunstone: 4000,
  taaffeite: 3150,
}
const PLAIN_BREATH = 3800

export const natureOf = (id) => NATURES[id] || PLAIN
export const breathOf = (id) => BREATHS[id] || PLAIN_BREATH
