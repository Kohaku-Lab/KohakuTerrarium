/** How the pages call a project. */

import { placeOf } from "@/platform/api/placeNode"

/**
 * The name of a project as the server gives it, `{name, above}`. `above` are the
 * folders around it that tell it from others of the same name, or its machine.
 */
export const projectLabel = (project) =>
  project?.name ? project.name + (project.above ? ` (${project.above})` : "") : ""

/** Whether what tells it from another of its name is its machine, which stands beside it anyway. */
export const isSaidBeside = ({ above, node }) =>
  above === node || (!!above && above === placeOf(node)?.place)
