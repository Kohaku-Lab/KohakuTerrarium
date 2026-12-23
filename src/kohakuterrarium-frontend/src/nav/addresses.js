/**
 * The addresses of the app for the router. The app draws tabs and never a page of
 * the router, so an address is matched without loading the page file behind it.
 */

const Nothing = { render: () => null }

export const addressesOf = (routes) =>
  routes.map(({ component, children, ...route }) => ({
    ...route,
    ...(component && { component: Nothing }),
    ...(children && { children: addressesOf(children) }),
  }))
