---
name: web_search
description: 'Search the web and return titles, URLs and snippets. Use it whenever you need current or outside facts. Not for reading one page - use web_fetch.'
category: builtin
tags: [web, search]
---

# web_search

Runs a search and returns ranked results.

## Arguments

| Arg | Type | Req | Description |
| --- | --- | --- | --- |
| query | string | yes | Search query |
| max_results | integer | no | Maximum results, default 10 |
| need_content | boolean | no | Include page content; default as set for the tool |
| ori_question | string | no | The question behind the query, 1–128 characters |
| run_in_background | boolean | no | Return immediately; the result arrives in a later turn |

## Behavior

- Results are summaries; follow up with `web_fetch` for pages.

## Reference

`need_content` and `ori_question` are there only while the user chose the backend
`deepseek_api`.
