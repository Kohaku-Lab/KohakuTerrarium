/**
 * The v2 "Add to session" dialog as pure data: the empty form, its
 * validation, and the ordered steps that apply it. A creature comes from a
 * config (catalog entry, local path or @pkg ref) or an inline YAML
 * document, then gets wired; a terrarium recipe merges into the session; a
 * channel gets members. The kind "guest" has a panel of its own: Claude Code, Codex, agy
 * and others. Steps name the creature being added as NEW so the
 * runner can substitute its id once the server returns it.
 */

export const ADD_KINDS = [
  { id: "creature", icon: "i-carbon-bot" },
  { id: "inline", icon: "i-carbon-code" },
  { id: "terrarium", icon: "i-carbon-network-3" },
  { id: "channel", icon: "i-carbon-flow-stream" },
  { id: "guest", icon: "i-carbon-partnership" },
]

export const NEW = "$new"

const DIRECTIONS = ["listen", "send"]

const NAME_RE = /^[\p{L}\p{N}][\p{L}\p{M}\p{N}_.-]{0,63}$/u

/** Whether `name` is a valid creature or channel name; letters of any script count. */
export function isValidName(name) {
  return NAME_RE.test(String(name || ""))
}

export function emptyAddForm(kind = "creature") {
  return {
    kind,
    name: "",
    configPath: "",
    configYaml: "",
    // Another model than that of the config.
    llm: "",
    recipePath: "",
    description: "",
    listen: [],
    send: [],
    newChannels: [],
    outputTo: "",
    inputsFrom: [],
    // Another machine than that of the session, and its folder to work in.
    machine: "",
    pwd: "",
    // A place where only its tools work, in the folder `pwd` there.
    place: "",
    listeners: [],
    senders: [],
  }
}

/** The channel that brings a creature of another machine into a session without one. */
const TEAM = "team"

/** The channels a creature on another machine starts with: those chosen, else one of the session, else a new one. */
export function joinedChannels(form, channels = []) {
  if (form.listen.length || form.send.length) return {}
  if (channels.length) return { listen: [channels[0]], send: [channels[0]] }
  return { newChannels: [TEAM], listen: [TEAM], send: [TEAM] }
}

const isCreatureKind = (kind) => kind === "creature" || kind === "inline"

/** New channels the creature listens to or sends on; the rest are not created. */
export function usedNewChannels(form) {
  const used = new Set([...form.listen, ...form.send])
  return form.newChannels.filter((ch) => used.has(ch))
}

/**
 * Errors keyed by field ({field: stringKey}); empty when the form can be
 * applied. `ctx`: {creatures: string[], channels: string[]} already in the
 * session.
 */
export function validateAddForm(form, ctx = {}) {
  const creatures = new Set(ctx.creatures || [])
  const channels = new Set(ctx.channels || [])
  const errors = {}
  if (isCreatureKind(form.kind)) {
    const name = form.name.trim()
    if (!name) errors.name = "add.err.nameRequired"
    else if (!isValidName(name)) errors.name = "add.err.nameFormat"
    else if (creatures.has(name)) errors.name = "add.err.nameTaken"
    if (form.kind === "creature" && !form.configPath.trim())
      errors.config = "add.err.configRequired"
    if (form.kind === "inline" && !form.configYaml.trim()) errors.config = "add.err.yamlRequired"
    if (usedNewChannels(form).some((ch) => !isValidName(ch) || channels.has(ch))) {
      errors.newChannels = "add.err.channelName"
    } else if (
      [...form.listen, ...form.send].some(
        (ch) => !channels.has(ch) && !form.newChannels.includes(ch),
      )
    ) {
      errors.newChannels = "add.err.unknownChannel"
    }
    if (form.machine && !form.place && !form.pwd.trim()) errors.pwd = "add.err.pwdRequired"
    if (form.machine && !form.listen.length && !form.send.length)
      errors.newChannels = "add.err.joinsByChannel"
    if (form.outputTo && !creatures.has(form.outputTo)) errors.outputTo = "add.err.unknownTarget"
    if (form.inputsFrom.some((c) => !creatures.has(c))) errors.inputsFrom = "add.err.unknownTarget"
  } else if (form.kind === "terrarium") {
    if (!form.recipePath.trim()) errors.config = "add.err.recipeRequired"
  } else if (form.kind === "channel") {
    const name = form.name.trim()
    if (!name) errors.name = "add.err.nameRequired"
    else if (!isValidName(name)) errors.name = "add.err.nameFormat"
    else if (channels.has(name)) errors.name = "add.err.channelTaken"
    if ([...form.listeners, ...form.senders].some((c) => !creatures.has(c))) {
      errors.members = "add.err.unknownTarget"
    }
  }
  return errors
}

/**
 * Ordered steps for a valid form. Step ops: addChannel {name,
 * description}, addCreature {body}, wire {creature, channel, direction},
 * addOutput {from, to}, applyRecipe {configPath}. The creature is added
 * first, so a config the server rejects leaves nothing behind; channel
 * membership is wired after the add so every session kind takes it. The
 * `creatures` of the session join a channel that comes with the creature.
 * One on another machine starts there (startThere {body}) and comes into the
 * session by its first channel (join {channel, direction}). `placed` is what the start
 * says of a place where only its tools work.
 */
export function buildAddPlan(form, creatures = [], placed = {}) {
  const steps = []
  if (isCreatureKind(form.kind)) {
    const name = form.name.trim()
    const body = { name }
    if (form.kind === "creature") body.config_path = form.configPath.trim()
    else body.config_yaml = form.configYaml
    if (form.llm) body.llm = form.llm
    Object.assign(body, placed)
    const pwd = form.place ? {} : { pwd: form.pwd.trim() }
    steps.push(
      form.machine
        ? { op: "startThere", body: { ...body, ...pwd, on_node: form.machine } }
        : { op: "addCreature", body },
    )
    for (const ch of usedNewChannels(form))
      steps.push(
        { op: "addChannel", name: ch, description: "" },
        ...DIRECTIONS.flatMap((direction) =>
          creatures.map((creature) => ({ op: "wire", creature, channel: ch, direction })),
        ),
      )
    const own = DIRECTIONS.flatMap((direction) =>
      form[direction].map((channel) => ({ op: "wire", creature: NEW, channel, direction })),
    )
    if (form.machine && own.length) own[0] = { ...own[0], op: "join" }
    steps.push(...own)
    if (form.outputTo) steps.push({ op: "addOutput", from: NEW, to: form.outputTo })
    for (const src of form.inputsFrom) steps.push({ op: "addOutput", from: src, to: NEW })
  } else if (form.kind === "terrarium") {
    steps.push({ op: "applyRecipe", configPath: form.recipePath.trim() })
  } else if (form.kind === "channel") {
    const name = form.name.trim()
    steps.push({ op: "addChannel", name, description: form.description.trim() })
    for (const c of form.listeners)
      steps.push({ op: "wire", creature: c, channel: name, direction: "listen" })
    for (const c of form.senders)
      steps.push({ op: "wire", creature: c, channel: name, direction: "send" })
  }
  return steps
}

/** The steps as they are told: who listens to a channel, or sends to it, is one step with `creatures`. */
export function toldSteps(steps) {
  const told = []
  for (const step of steps) {
    const { creature, ...wire } = step
    const wires = ["wire", "join"].includes(step.op)
    const same = (one) => wires && one.channel === step.channel && one.direction === step.direction
    const earlier = told.find(same)
    if (earlier) earlier.creatures.push(creature)
    else told.push(wires ? { ...wire, op: "wire", creatures: [creature] } : step)
  }
  return told
}

/** `base` reduced to a valid name, suffixed -2, -3, … until it is not in `taken`. */
export function suggestName(base, taken = []) {
  const used = new Set(taken)
  const cleaned = String(base || "")
    .replace(/^@[^/]+\//, "")
    .replace(/[\\/]+$/, "")
    .split(/[\\/]/)
    .pop()
    .replace(/\.(ya?ml|json|txt)$/i, "")
    .replace(/[^\p{L}\p{M}\p{N}_.-]+/gu, "-")
    .replace(/^[^\p{L}\p{N}]+/u, "")
  const stem = [...cleaned].slice(0, 56).join("") || "creature"
  if (!used.has(stem)) return stem
  for (let i = 2; ; i += 1) if (!used.has(`${stem}-${i}`)) return `${stem}-${i}`
}

/** Toggle `value` in a list field, returning a new list. */
export function toggleIn(list, value) {
  return list.includes(value) ? list.filter((v) => v !== value) : [...list, value]
}
