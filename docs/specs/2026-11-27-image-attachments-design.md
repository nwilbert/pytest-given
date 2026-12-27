# Image Attachments — Design Spec

✅ [spec/image-attachments](https://nwilbert.github.io/pytest-given/dev/examples/self-report.html#tag=spec/image-attachments) (12 ✅)

## Goal

A step can attach a screenshot or another image. The HTML report shows it inline, the Markdown report links it, and the delta tells a changed image from an unchanged one. A screenshot is the attachment a UI test most wants, and other runners' tools record them (JGiven, Playwright, Selenium). A recorder in another language writes `FileAttachment`s into its own report by the same schema ([other languages](2026-11-22-language-neutral-schema-design.md#other-languages)).

This builds on the [language-neutral schema](2026-11-22-language-neutral-schema-design.md), which has landed. `FileAttachment` and the image content types are additions that leave every v1 report and delta valid, so they join v1 [without a version bump](../site/json-schemas.md#versions). An older pytest-given refuses a report or delta that holds an image, and reads one without images as before.

## Non-goals

- **Open attachment content types.** Text, JSON and the image types below are all a report holds. Video, PDFs and other MIME types belong to the extension question that the [language-neutral schema](2026-11-22-language-neutral-schema-design.md#non-goals) leaves open. Playwright's videos and traces are the first runner artifacts this leaves out.
- **Thumbnails.** The browser scales an image down, and no smaller copy is generated.
- **Showing an image already expanded**, as JGiven's `showDirectly()` does. Every image opens from its badge. An optional field can add it later without a version bump.
- **A zipped report** holding the JSON and its images. Paths are relative, so a zip of the document and its folder works once unpacked, and `--given-embed-attachments` covers sharing the HTML as one file.
- **A pixel tolerance or a visual diff** in the delta. Images compare byte for byte, which is predictable and needs no image library, so one different pixel or other PNG metadata reads as a change.

## Approaches

**By reference** (chosen). A report holds images **by reference**: the bytes live in files beside the report, and the JSON names them.

**Embedded** (rejected). JGiven stores every image as base64 inside its JSON, a third larger than the file, with no size limit, and only its HTML generator moves them out into files. For pytest-given that would bloat the JSON every reader loads (`jq`, `delta`, `citations`, `coverage`) and the page data the HTML decodes at load. A few hundred 200 KB screenshots make tens of megabytes.

## The schema

A new attachment type, `FileAttachment`, sits beside `Attachment` and `AttachmentRef` wherever a step attachment or an attachment cell may:

| Field | Type | Meaning |
|---|---|---|
| `label` | string | As on `Attachment`. |
| `content_type` | `image/png`, `image/jpeg`, `image/gif`, `image/webp` or `image/svg+xml` | The file's format. |
| `path` | string | The file, relative to the document's directory, POSIX-separated and not percent-encoded. The schema forbids an absolute path, a Windows drive, a backslash and a `..` segment. |
| `sha256` | string | The file's SHA-256, 64 lowercase hex digits. |

`AttachmentRef.content_type` takes the image types too. The shape admits other file types later without a new type. No reader needs a file's size, so the schema holds none. *My call.*

**Files are content-addressed**: pytest-given writes them as `<document file name>.attachments/<sha256>.<extension>`, beside the document: `report.html` has `report.html.attachments/`. The same screenshot attached in several cases is stored once, and pytest-xdist workers cannot collide. Each document owns its folder, so `report.json` and `report.html` each hold a copy: with a shared folder, re-rendering one could delete an image the other still names. A document written through a symlink has the folder at both ends, beside the link and beside the real file. If the two names differ, the folder has both: `report.html`, a link to `site/page.html`, has `report.html.page.html.attachments/`, since `site/` may hold a `report.html` with images of its own. A document whose file name, or whose real file's name, no `path` may hold, one with a backslash or that starts like a Windows drive, is refused. That layout is how pytest-given writes the files, not part of the schema: a reader follows `path` and never builds one.

## Writing

**`attach(label, content)`** takes images:

- `bytes`, or a `bytearray`, `memoryview` or `io.BytesIO` holding them, are an image whose format the signature tells (PNG, JPEG, GIF, WebP). Bytes of no known format raise, naming the `content_type` keyword.
- A `pathlib.Path` is read when `attach` is called, so a file later overwritten or deleted does no harm. It is stored the same way. The signature decides the format, not the extension: a JPEG named `.png` is stored as `image/jpeg`. A `.svg` path without a signature is `image/svg+xml`. A path that cannot be read raises its own `OSError`, since the test failed to produce the file. A file that is no image raises, suggesting `attach(label, path.read_text())` for a text file.
- `content_type='image/svg+xml'` states that a `str`, `bytes` or `Path` is an SVG, which has no signature. Without it a `str` is always text, never a path or an SVG. The other image types are accepted on `bytes` and a `Path` whose signature agrees. Any other use of the keyword raises. *My call.*

- ✅ [An attached file's format comes from its signature, and only an SVG's, which has none, from its extension](https://nwilbert.github.io/pytest-given/dev/examples/self-report.html#scenario=tests/unit/capture/test_images.py::test_a_files_signature_beats_its_extension)
- ✅ [A test that attaches `bytes` or a path that is no image, or not of the format it names, fails the run, and the message says what to pass](https://nwilbert.github.io/pytest-given/dev/examples/self-report.html#scenario=tests/integration/test_plugin_images.py::test_what_is_no_image_fails_the_run)

Today `bytes` and a `Path` are both stored as JSON strings, of the `repr` and of the path, so this is a **Breaking.** entry: `attach(label, str(content))` keeps the old text.

During a run, the pytest recorder writes each payload once into a staging directory, so a capture carries only references. An image waits in memory until its test's fixtures are torn down, since a fake file system such as pyfakefs hides the directory while the test runs. A worker on another machine does not have that directory, so a run that attaches an image there is refused. The main process creates it in the system's temp folder (`tempfile.mkdtemp`), hands its path to pytest-xdist workers and removes it when the session ends. A killed run leaves files only there, not in the project. A run that writes no report file stages nothing, but `attach` still reads and checks each image, so a bad one fails with or without a report. pytest's own temp directory doesn't fit: it keeps the last runs' files, and gives each worker a directory of its own.

`emit_sinks` keeps each document's folder to the images the document names. It copies in the missing ones, writes the documents, and then removes the files no longer named, so an interrupted run leaves extra files rather than a document without its images. It removes only files named `<sha256>.<known extension>`, never one the input itself names or the copy of one the input lost, and the folder once it is empty. A failed run that discards a document discards its images by the same rule, but none where the input could not be read: it may keep its images in that very folder.

- ✅ [An image attachment lands in a folder beside each report file, which names it by path and hash](https://nwilbert.github.io/pytest-given/dev/examples/self-report.html#scenario=tests/integration/test_plugin_images.py::test_an_attached_image_is_stored_beside_each_report_file)
- ✅ [Writing a report again removes the images it no longer names, and no other file](https://nwilbert.github.io/pytest-given/dev/examples/self-report.html#scenario=tests/unit/report/test_images.py::test_an_image_the_document_no_longer_names_is_removed)

A recorder in another language writes the files beside its report itself, in any layout, since a reader only follows `path`.

## Reading

- **HTML.** An image attachment's badge expands to `<img loading="lazy">` with the relative path, scaled down by CSS to the content width. An SVG goes through `<img>` too, never inlined into the page, so no script in it runs. A click enlarges the image to the window, and an image larger than the window switches to its full size on another click and scrolls. The next click closes it. `--given-embed-attachments`, and `--embed-attachments` on `pytest-given report` and `pytest-given delta`, inline every image in the HTML as a data URI and write no folder for it, for a page that has to travel as one file. The JSON and Markdown keep theirs.
- **Markdown.** `![label](path)`, relative to the Markdown file, after the step's 📎 or in the parameter table's cell. Markdown printed to stdout has no folder to link into, so it names the image instead: `[image: Screenshot, image/png]`.
- **Links.** The HTML and the Markdown percent-encode the path, since a document's file name may hold a space, `#` or `%`.
- **`pytest-given report`** resolves each path against the input JSON's directory, then against the real file's if the JSON is a symlink, and copies the files into the new document's folder.
- **A missing file** is a warning naming it, for `pytest-given report` and `pytest-given delta` alike, and the image then shows as its label. A copy an earlier run left in the document's own folder stands in for it, without a warning, so writing a document again never loses its last copy. Markdown for stdout only names its images, so it opens no file and neither warns nor checks a hash. The delta shows an image that one side lost from the other side's file when the hash is the same. It still compares such an image, as it needs only the `sha256`.
- **A file that doesn't match its `sha256`** is an error for both commands, exit code 2, naming the file, the recorded hash and the one found. A missing file has a harmless cause, a JSON moved without its folder. A mismatch means the file changed after the report was written, or the recorder hashed it wrong, so the report would show the wrong image and the delta would compare the wrong hash.
- **The delta** pairs image attachments by label, as it pairs text. Two with equal `content_type` and `sha256` are unchanged, and any other two are `modified`, without a line diff. So is a label whose attachment changed between text and an image. An attachment cell of a parameter table compares the same way: a changed cell with an image on either side gives a `CellDelta` whose `lines` is empty. The delta page shows the before and after images side by side, and the delta writer copies both sides' referenced files into the folder of each document it writes, rewriting the paths. Content addressing lets both sides share it.
- **Citations.** The body of a narrated `<details>` citation leaves images out, since the citing document has no folder of images beside it and the citation's link opens the report that shows them. It drops an image's line under its step, an `attachment` column that holds only images with its badge line, and leaves an image cell of a mixed column blank. So no change to an image makes a citation stale. Text and JSON attachments stay as they are.
- **Coverage** reads no attachments.

Scenarios:

- ✅ [With `--given-embed-attachments`, the HTML holds its images and travels as one file](https://nwilbert.github.io/pytest-given/dev/examples/self-report.html#scenario=tests/integration/test_plugin_images.py::test_embedded_images_leave_the_html_one_file)
- ✅ [Markdown printed to stdout names an image, having no folder to link into](https://nwilbert.github.io/pytest-given/dev/examples/self-report.html#scenario=tests/integration/test_plugin_images.py::test_markdown_on_stdout_names_an_image)
- ✅ [`pytest-given report` copies the images of a saved report beside the document it writes](https://nwilbert.github.io/pytest-given/dev/examples/self-report.html#scenario=tests/integration/test_cli.py::test_cli_report_copies_the_images)
- ✅ [`pytest-given report` warns about an image whose file is missing, and shows its label instead](https://nwilbert.github.io/pytest-given/dev/examples/self-report.html#scenario=tests/integration/test_cli.py::test_cli_report_warns_about_a_missing_image)
- ✅ [`pytest-given report` refuses an image that does not match its recorded hash](https://nwilbert.github.io/pytest-given/dev/examples/self-report.html#scenario=tests/integration/test_cli.py::test_cli_report_refuses_a_changed_image)
- ✅ [A replaced image marks its scenario changed, and the delta report shows both images](https://nwilbert.github.io/pytest-given/dev/examples/self-report.html#scenario=tests/integration/test_cli_delta.py::test_a_changed_image_is_shown_on_both_sides)
- ✅ [An image that is the same in both reports leaves its scenario unchanged](https://nwilbert.github.io/pytest-given/dev/examples/self-report.html#scenario=tests/integration/test_cli_delta.py::test_the_same_image_leaves_its_scenario_unchanged)
- ✅ [A narrated citation leaves images out, so a new screenshot makes none stale](https://nwilbert.github.io/pytest-given/dev/examples/self-report.html#scenario=tests/unit/citations/test_check.py::test_a_new_image_leaves_a_narrated_citation_current)


## Glossary

| Row | Change |
|---|---|
| Attachment | A labeled piece of text, JSON or an image bound to the step being narrated. An image lives in a file beside the report, which names it. |

## Documentation and skills

- `docs/site/guide/attachments.md` and the authoring skill's `references/api.md` for images through `attach`.
- `docs/site/markdown-report.md` for how the Markdown shows an image, `docs/site/configuration/pytest-options.md` and `docs/site/cli.md` for the embed flags, and the navigating skill's `references/report-json.md` for the new object in a step and an `attachment` cell.
- `docs/site/guide/citations.md` and the citing skill for a narrated citation leaving images out.
- **The self-contained claim.** `README.md` and the site's `index.md`, `html-report.md`, `getting-started.md` and `bdd.md` promise one HTML file, the first three with no external assets. That stays true of a report without images. With images, it needs its `.attachments/` folder or `--given-embed-attachments`, and `html-report.md` says so.
- **Committed reports.** `docs/site/guide/attachments.md` advises `**/*.attachments/** -text` in `.gitattributes`. Without it, Git on Windows may rewrite an SVG's line endings, and its hash no longer matches.
- **Publishing steps** that copy the HTML alone: `docs/site/guide/citations.md` copies the folder too, or embeds the images. The docs build renders the example reports into the site, which writes their folders there.
- `docs/site/delta-report.md` and the delta skill for how an image attachment shows as changed, with a warning that the comparison is exact: a clock, an animation or another platform's font rendering marks the scenario as changed in every delta. The advice is to freeze time, turn animations off and compare reports from one platform. The pull request recipe gets the before report with its images, not the JSON alone.
- `docs/site/schemas/report-v1.schema.json` and `delta-v1.schema.json`, rewritten with `uv run nox -s schemas -- --same-contract`.

## This repository's own reports

- **The example** attaches a fixed image file committed beside its test, not a fresh screenshot. The Markdown report holds the image's hash, and `reports_current` fails on any changed Markdown.
- **The kept release deltas** in `docs/deltas/` and the self-report delta CI uploads for a pull request are rendered with `--embed-attachments`, since `docs_build` and the upload each take the HTML file alone.
- **`.gitattributes`** gets the `**/*.attachments/** -text` line too.
- **CI's before report** comes from `git show`, which brings the JSON without its images. It extracts the report's whole directory at `HEAD^1` instead.

## Commits

Three commits, each passing the default gate with its self-report regenerated: reading, writing and comparing images; `attach` and the pytest run, with the documentation; the example and this repository's own reports. The scenarios they add carry the tag `spec/image-attachments`, which this spec cites.
