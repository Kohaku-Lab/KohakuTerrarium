/**
 * The name of a project as the server gives it, `{name, above}`. `above` are the
 * folders around it that tell it from others of the same name, or its machine.
 */
export const projectLabel = (project) =>
  project?.name ? project.name + (project.above ? ` (${project.above})` : "") : ""
