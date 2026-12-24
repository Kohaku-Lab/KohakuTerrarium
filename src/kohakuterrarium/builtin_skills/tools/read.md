---
name: read
description: 'Read a file: text with line numbers, images or PDF pages. Use it to inspect any file, and before write or multi_edit. Not for notebooks - use notebook_read.'
category: builtin
tags: [file, io]
---

# read

Returns text with the number of each line and a tab before it, images for direct
inspection, or per-page text plus rendered images for PDFs.

## Arguments

| Arg | Type | Req | Description |
| --- | --- | --- | --- |
| path | string | yes | File to read |
| offset | integer | no | First line to read, counted from 1 as in the output; first page for PDF |
| limit | integer | no | Count to read; lines for text, pages for PDF |

## Behavior

- Reading a file is what unlocks `write` and `multi_edit` on it; both refuse
  otherwise, and refuse again if the file changed since you read it.
- One call gives 2000 lines or about 25,000 tokens; the end of the output says
  which `offset` goes on. Images may have 20MB.
- In the text of a PDF a row of a table is one line with `|` between its cells; the
  picture of the page settles what the text leaves unclear.
- PDFs over 20 pages require an explicit offset/limit range.
- A path that is not there is answered with the files of that name.
- Binary files are rejected; open them with a library through `python`.

## Limits

- Text in UTF-16 or an old encoding of Windows (Big5, GBK, Shift JIS, cp1252 ...)
  is recognized and named at the end; edits keep the encoding and the line endings.
- Image formats: png, jpg, jpeg, gif, webp. An svg is read as text. Convert anything else first.
- Lines longer than 2000 characters are cut with a notice; `limit=1` shows one whole.

## Reference

### Output format

```
1	first line content
2	second line content
```

### PDF paging

`offset` and `limit` count pages, so `offset=5, limit=10` reads pages 5-14.
PDF support depends on optional dependencies; report the error to the user if
it is unavailable rather than falling back silently.
