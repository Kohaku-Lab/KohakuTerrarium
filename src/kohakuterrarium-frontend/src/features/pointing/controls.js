/**
 * The controls a guide can point at. Each has `data-control` with this name in the page;
 * a name that ends with ":" is one of many and goes on with the thing it belongs to
 * (`key.edit:openai`). A guide names nothing else.
 */
export const CONTROLS = {
  "keys.unfold": { place: "settings/providers", what: "shows the providers without a key" },
  "key.edit:": { place: "settings/providers", what: "opens the field for the key of a provider" },
  "key.field:": { place: "settings/providers", what: "takes the key; only the user fills it in" },
  "key.save:": { place: "settings/providers", what: "saves the key" },
}

/** What is known about the control `name`; undefined when no page has it. */
export function controlOf(name) {
  const at = name.indexOf(":")
  return CONTROLS[at < 0 ? name : name.slice(0, at + 1)]
}
