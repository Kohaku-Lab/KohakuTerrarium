/** Where the result of a creature goes besides the conversation, as `{ name, about, icon, always }`. */

export function outsOf(config, t) {
  const wired = (config.output_wiring || [])
    .map((one) => (typeof one === "string" ? { to: one } : one))
    .filter((one) => one?.to)
    .map(({ to }) => ({
      name: to,
      about: t("design.gives.wired"),
      icon: "i-carbon-bee-bat",
      always: true,
    }))
  const named = Object.keys(config.output?.named_outputs || {}).map((name) => ({
    name,
    about: t("design.gives.named"),
    icon: "i-carbon-send-alt",
    always: false,
  }))
  return [...wired, ...named]
}
