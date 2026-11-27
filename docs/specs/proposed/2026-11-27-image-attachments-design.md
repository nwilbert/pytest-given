# Image Attachments — Design Spec

## Goal

A step can attach a screenshot or another image. The HTML report shows it inline, the Markdown report links it, and the delta tells a changed image from an unchanged one. A screenshot is the attachment a UI test most wants, and other runners' tools record them (JGiven, Playwright, Selenium). The [.NET](2026-11-10-dotnet-integration-design.md), [JVM](2026-11-22-jvm-integration-design.md) and [TypeScript](2026-11-22-typescript-integration-design.md) integrations attach them through the rules below.

This builds on the [language-neutral schema](../2026-11-22-language-neutral-schema-design.md) and lands after it. The report and delta schemas are both still at version 1 and unreleased, so `FileAttachment` joins v1 without a version bump **only if it lands before the next release**. Landing it after the release means bumping `REPORT_SCHEMA_VERSION` and `DELTA_SCHEMA_VERSION`.

## Non-goals

- **Open attachment content types.** Text, JSON and the image types below are all a report holds. Video, PDFs and other MIME types belong to the extension question that the [language-neutral schema](../2026-11-22-language-neutral-schema-design.md#non-goals) leaves open. Playwright's videos and traces are the first runner artifacts this leaves out ([TypeScript integration](2026-11-22-typescript-integration-design.md)).
- **Thumbnails.** The browser scales an image down, and no smaller copy is generated.

## Approaches

**By reference** (chosen). A report holds images **by reference**: the bytes live in files beside the report, and the JSON names them.

**Embedded** (rejected). JGiven stores every image as base64 inside its JSON, a third larger than the file, with no size limit, and only its HTML generator moves them out into files. For pytest-given that would bloat the JSON every reader loads (`jq`, `delta`, `citations`, `coverage`) and the page data the HTML decodes at load. A few hundred 200 KB screenshots make tens of megabytes.

## The schema

A new attachment type, `FileAttachment`, sits beside `Attachment` and `AttachmentRef` wherever a step attachment or an attachment cell may:

| Field | Type | Meaning |
|---|---|---|
| `label` | string | As on `Attachment`. |
| `content_type` | `image/png`, `image/jpeg`, `image/gif`, `image/webp` or `image/svg+xml` | The file's format. |
| `path` | string | The file, relative to the document's directory, POSIX-separated. The schema forbids an absolute path and a `..` segment. |
| `sha256` | string | The file's SHA-256, 64 hex digits. |

`AttachmentRef.content_type` takes the image types too. The shape admits other file types later without a new type. No reader needs a file's size, so the schema holds none. *My call.*

**Files are content-addressed**: pytest-given writes them as `<document stem>.attachments/<sha256>.<extension>`, beside the document. `coffeeshop.json` and `coffeeshop.html` in one directory share `coffeeshop.attachments/`. The same screenshot attached in several cases is stored once, and pytest-xdist workers cannot collide. That layout is how pytest-given writes the files, not part of the schema: a reader follows `path` and never builds one.

## Writing

**`attach(label, content)`** takes images:

- `bytes` are an image whose format the signature tells (PNG, JPEG, GIF, WebP). Bytes of no known format raise, naming the `content_type` keyword.
- A `pathlib.Path` is read and stored the same way, and a `.svg` path as `image/svg+xml`. Today a `Path` is stored as a JSON string of the path, so this is a **Breaking.** entry: `attach(label, str(path))` keeps the old behavior.
- `content_type='image/svg+xml'` (or any image type) on a `str` or `bytes` states the format outright.

During a run, the pytest recorder writes each payload once into a staging directory the controller creates and hands to pytest-xdist workers, so a capture carries only references. `emit_sinks` copies the files its documents reference into each document's folder, and discards them with the documents on failure. *Builder's call:* where the staging directory lives.

The capture file of the [.NET](2026-11-10-dotnet-integration-design.md), [JVM](2026-11-22-jvm-integration-design.md) and [TypeScript](2026-11-22-typescript-integration-design.md) integrations carries `FileAttachment`s whose paths are relative to the capture file, and `ingest` copies them as `emit_sinks` does.

## Reading

- **HTML.** An image attachment's badge expands to `<img loading="lazy">` with the relative path, scaled down by CSS to the content width. An SVG goes through `<img>` too, never inlined into the page, so no script in it runs. `--given-embed-attachments`, and `--embed-attachments` on `pytest-given report`, inline every image as a data URI and write no folder, for a report that has to travel as one file.
- **Markdown.** `![label](path)`, relative to the Markdown file.
- **`pytest-given report`** resolves each path against the input JSON's directory and copies the files into the new document's folder. A missing file is a warning naming it, and the image then shows as its label.
- **The delta** pairs image attachments by label, as it pairs text. Two with equal `sha256` are unchanged, and two with different ones are `modified`, without a line diff. So is a label whose attachment changed between text and an image. An attachment cell of a parameter table compares the same way: two image cells with different `sha256`s give a `CellDelta` with no `lines`. The delta page shows the before and after images side by side, and the delta writer copies both sides' referenced files into its own folder, rewriting the paths. Content addressing lets both sides share it.
- **Citations and coverage** read no attachments.

## Glossary

| Row | Change |
|---|---|
| Attachment | A labeled piece of text, JSON or an image bound to the step being narrated. An image lives in a file beside the report, which names it. |

## Documentation and skills

- `docs/site/guide/attachments.md` and the authoring skill's `references/api.md` for images through `attach`, and the deployment pages for the `.attachments/` folder a report now brings along. The docs site publishes the example reports' folders with them.
- `docs/site/delta-report.md` for how an image attachment shows as changed.
- `docs/site/schemas/report-v1.schema.json` and `delta-v1.schema.json`, rewritten with `uv run nox -s schemas -- --same-contract` while v1 is unreleased.

## Commits

One commit, after the language-neutral schema's: image attachments, with an example test that attaches one, so the example reports show it. It runs the default gate, regenerates `examples` and `self_report`, and commits only reports whose content changed. The scenarios it adds carry the tag `spec/image-attachments`, and this spec cites it once they exist.

## Left to the builder

- Where the staging directory for image attachments lives during a run.
