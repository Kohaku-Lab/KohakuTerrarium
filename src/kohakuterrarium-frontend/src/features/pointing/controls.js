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
  "setup.way:": { place: "settings/setup", what: "a way to connect a model" },
  "setup.value:": { place: "settings/setup", what: "a field: key, address, model or code" },
  "setup.send": { place: "settings/setup", what: "sends what was typed" },
  "setup.key-page": { place: "settings/setup", what: "opens the page where the key is made" },
  "setup.sign-in": { place: "settings/setup", what: "opens the page to sign in" },
  "setup.models": { place: "settings/setup", what: "the models to choose from" },
  "setup.problem": { place: "settings/setup", what: "says what went wrong" },
  "setup.done": { place: "settings/setup", what: "a model has answered" },
}

/** What is known about the control `name`; undefined when no page has it. */
export function controlOf(name) {
  const at = name.indexOf(":")
  return CONTROLS[at < 0 ? name : name.slice(0, at + 1)]
}
