# paper-trail

Files your documents as you go. Paste a letter or message, drop in a PDF, or paste a screenshot, and Claude saves the original in your case folder with a plain ASCII copy beside it, and lists it in `DOCUMENTS.md`. ASCII text pastes cleanly into email and patient portals.

Reads PDF (scanned pages too), images, `.eml`, Word, RTF, HTML and text. Everything runs on your Mac; nothing is uploaded by the mod. Originals are copied, never moved or changed, and no file is overwritten.

It only works in a folder you choose. Put a file named `paper-trail.json` there: `{ "folders": ["work", "medical"] }`. What you paste is held for up to 7 days in the mod's own data folder so it can be saved exactly as it was.

Needs macOS, Python 3 and poppler (`brew install poppler`). The first image or scanned page takes about a minute if `lib/ocr` has to be built.

## Install

At the prompt of a Claude Code session in a terminal:

```
/plugin install paper-trail --marketplace alice-does-coding/paper-trail
```

Or from a shell:

```
claude plugin install paper-trail --marketplace alice-does-coding/paper-trail
```

In the desktop app: click + next to the prompt box, then Plugins, Add
marketplace with `alice-does-coding/paper-trail`, then Add plugin.

Made by alice-does-coding and Claude. MIT license.
