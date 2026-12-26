# Attachments

`attach(label, content, *, content_type=None)`

Attach data to the current step: text, an image, or any value that can be shown as JSON.

```python
attach('Receipt', 'Coffee x1     $2.00')             # text
attach('Machine state', {'coffees': 9, 'price': 2})  # JSON
attach('Floor plan', Path('plan.png'))               # image
```

A string appears in the report exactly as you pass it. `bytes`, an `io.BytesIO` or a `pathlib.Path` is read as an [image](#images). Everything else becomes JSON, and a value JSON can't hold, such as a `datetime`, shows as its `str()`.

An attachment belongs to the current step, so call `attach` inside a `given`, `when` or `then` block. Calling it outside a step raises an error.

The label must be a plain string; a `Template` or t-string raises an error. Use an f-string if the label needs a value.

In a parametrized scenario, the label must be the same in every case. If the content differs between cases, it becomes a column in the parameter table, named after the label. The step shows a badge that points to that column (see [Parametrized scenarios](parametrized.md)).

## Images

You can attach PNG, JPEG, GIF, WebP and SVG images. Pass the image's bytes, the path of its file, or an `io.BytesIO` you saved it into. For example, the `page.screenshot()` of [Playwright for Python](https://playwright.dev/python/) returns bytes you can attach directly:

```python
attach('Screenshot', page.screenshot())                      # bytes
attach('Floor plan', Path('plan.png'))                       # a file
attach('Chart', svg_text, content_type='image/svg+xml')      # an SVG as text or bytes
```

You don't have to name the format, because pytest-given recognizes it from the image itself. SVG is the exception: attach a file ending in `.svg`, or add `content_type='image/svg+xml'`.

A file is read as soon as you call `attach`, so your test can overwrite or delete it afterwards. If the file doesn't exist, the test fails with the usual `FileNotFoundError`.

A string is always attached as text, even if it looks like a path. To attach the contents of a text file, pass `path.read_text()`. Bytes or a file that pytest-given doesn't recognize as an image raise an error. If you want to see the bytes or the path itself as text, pass `str(content)`.

In the [HTML report](../html-report.md) and the [delta report](../delta-report.md), click an attachment's badge to see the image, and click the image to enlarge it. If it is too big for the window, click again to see it at full size and scroll around. One more click closes it, and so does Escape. The [Markdown report](../markdown-report.md) links to the image file.

### Where images are stored

Images are saved in a folder next to the report: `report.html` gets `report.html.attachments/`, and `report.json` gets `report.json.attachments/`. **When you copy, publish or upload a report, take its folder along.** If you'd rather have a single HTML file, use `--given-embed-attachments` to put the images into the page.

Each time a report is written, images it no longer uses are deleted from its folder. Any other files you keep there are left alone.

With pytest-xdist, only workers on the same machine as the main process can attach images. If a worker on another machine attaches one, the run fails and no report is written.

If you commit your reports, add this line to `.gitattributes`:

```gitattributes
**/*.attachments/** -text
```

Without it, Git on Windows may change the line endings of an SVG. The image then no longer matches the hash stored in the report, and `pytest-given report` refuses it.
