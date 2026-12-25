/** The last part of a reference: `@kt-biome/creatures/general` is `general`. */
export const baseName = (ref) =>
  String(ref || "")
    .split(/[\\/]/)
    .filter(Boolean)
    .at(-1) || ""
