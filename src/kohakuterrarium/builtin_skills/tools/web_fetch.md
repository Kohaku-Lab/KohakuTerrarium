---
name: web_fetch
description: 'Fetch one URL and return it as markdown. Use it to read a page, PDF or API whose address you have. Not for finding pages - use web_search.'
category: builtin
tags: [web]
---

# web_fetch

Fetches a page and converts it to markdown.

## Arguments

| Arg | Type | Req | Description |
| --- | --- | --- | --- |
| url | string | yes | Absolute URL |
| max_length | integer | no | Maximum characters of the page, up to 100000; default as many as fit |
| offset | integer | no | Character to start at, of a PDF the page; a cut answer names the one that goes on |
| links | boolean | no | Also list the links outside the text, as in menus |
| run_in_background | boolean | no | Return immediately; the result arrives in a later turn |

## Behavior

- Scripts and styling are stripped; what returns is the readable text, its links with
  whole addresses. The end says how many more links the page has.
- A PDF comes as `read` gives it: text and a picture of each page, 20 pages at a time.
- A page that draws its text by scripts is read in an empty browser, without any
  login, where a browser is there.

## Limits

- HTTP and HTTPS only, with a host and no URL credentials; maximum URL length
  is 8192 characters. Pages behind authentication will not load.
