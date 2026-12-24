/**
 * kt.ui inline markup: finds the ``<ui>`` blocks of a reply (``split.js``), reads their tags
 * (``lex.js``) and turns each into a kt.ui v1 spec (``convert.js``).
 *
 * Twin of ``kohakuterrarium/builtins/kt_ui/markup/``; both run
 * ``tests/fixtures/kt_ui_markup.json``.
 */

export { convertMarkup, readMarkup } from "./convert.js"
export { mayHaveMarkup, splitMarkup } from "./split.js"
