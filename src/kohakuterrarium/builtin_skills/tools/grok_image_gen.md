---
name: grok_image_gen
description: 'Generate or edit an image with xAI''s image endpoint. Use it for pictures, illustrations and photo edits on xAI. Not for other providers - use image_gen.'
category: builtin
tags: [media]
---

# grok_image_gen

Provider-specific image generation for xAI models.

## Arguments

| Arg | Type | Req | Description |
| --- | --- | --- | --- |
| prompt | string | yes | What to produce |
| title | string | no | A new image's short name, also of its file |
| pearl | string | no | The image to change, by the id its result gave; makes its next version |
| action | string | no | `generate` (default) or `edit` |
| image_url | string | no | Source image for `edit` without `pearl`: HTTP(S), data URL, local `file://` reference, or session artifact URL |
| n | integer | no | How many images, 1 to 10 |
| aspect_ratio | string | no | `auto`, or a ratio such as `1:1`, `16:9`, `9:16` |
| resolution | string | no | `1k` or `2k` |
| quality | string | no | `low` or `medium` |
| model | string | no | xAI image model; omit for the configured one |

## Behavior

- Only available when the bound model is an xAI model with image support.
- Local image references are inlined before editing; unresolved references fail before a request is sent.
