---
name: read
description: 'Read a file: numbered text, images, PDFs, sound, video. Use it to inspect any file, and before write or multi_edit. Not for notebooks - use notebook_read.'
category: builtin
tags: [file, io]
---

# read

Returns text with the number of each line and a tab before it, images for direct
inspection, or per-page text plus rendered images for PDFs. A sound or a video is
played to you if you can hear or watch it. Otherwise you get how long and loud it is, and
pictures from a video.

## Arguments

| Arg | Type | Req | Description |
| --- | --- | --- | --- |
| path | string | yes | File to read |
| offset | integer | no | First line to read, counted from 1 as in the output; first page for PDF; for sound and video the second to begin at |
| limit | integer | no | Count to read; lines for text, pages for PDF, seconds for sound and video |

## Behavior

- Reading a file is what unlocks `write` and `multi_edit` on it; both refuse
  otherwise, and refuse again if the file changed since you read it.
- One call gives 2000 lines or about 25,000 tokens; the end of the output says
  which `offset` goes on. Images may have 20MB.
- PDFs over 20 pages require an explicit offset/limit range.
- Of a long sound or video you get the beginning, and which `offset` goes on.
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
### Sound and video

`offset=90, limit=30` plays from 1:30 to 2:00. The first line of the answer has the length,
the size of the picture, channels, sample rate, loudness (LUFS) and true peak (dBFS) of the
part you asked for, so you can also measure a mix you cannot hear. A shorter part of a video
gives pictures that lie closer together.

### Dependencies

PDF support depends on optional dependencies; report the error to the user if
it is unavailable rather than falling back silently.
