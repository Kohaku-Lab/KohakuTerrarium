# Budding

A running creature becomes two: the second one, its bud, has the same past, settings and notes, and
goes its own way in the same session. `src/kohakuterrarium/terrarium/budding/` does it.

- `asked.js`: which creature the dialog is about (`askForBud()`), and who can become two
- `BudDialog.vue`, `BudForm.vue`: the dialog, a sheet on a phone; `App.vue` holds it, so that every
  menu opens the same one
- `becomeTwo.js`: hands the button below an answer to the chat
- `useGiveBack.js`: has a bud tell the creature it comes from what it learned, and leave
- `api.js`: the requests
