# Spike: citations in Mermaid diagrams

Throwaway examples, to see how each form looks and works in different Markdown viewers (GitHub, VS Code preview, the Zensical docs site, Obsidian, ...). No pytest-given code reads any of this yet. Glyphs and summaries are copied from the current example reports by hand.

What to check in each viewer:

1. Does the diagram render at all, and are the emoji glyphs legible?
2. Do the nodes with a `click` link open the report, and in which tab?
3. Do the Mermaid comments (`%% ...`) stay invisible?
4. Does the citation list below a diagram (form 4) work, since that needs no new code?

## 1. Flowchart: glyph and summary in the label, `click` holds the link

A component diagram citing tags. The tags stand in for per-component tags (`component/citations`) that the self-report doesn't have yet.

```mermaid
flowchart TB
    cli["<b>cli/</b>"]
    citations["✅ <b>citations/</b><br/>(10 ✅)"]
    delta["✅ <b>delta/</b><br/>(39 ✅)"]
    grouping["✅ <b>grouping/</b><br/>(49 ✅)"]
    model["✅ <b>model/</b><br/>(72 ✅)"]

    cli --> citations
    cli --> delta
    citations --> model
    delta --> model
    grouping --> model

    click citations href "https://nwilbert.github.io/pytest-given/dev/examples/self-report.html#tag=spec/citations" _blank
    click delta href "https://nwilbert.github.io/pytest-given/dev/examples/self-report.html#tag=delta" _blank
    click grouping href "https://nwilbert.github.io/pytest-given/dev/examples/self-report.html#tag=parametrization" _blank
    click model href "https://nwilbert.github.io/pytest-given/dev/examples/self-report.html#tag=validation" _blank
```

What `citations update` would own here: the glyph at the start of each label and the `(... ✅)` summary at its end. The name between them stays yours. The link lives in the `click` line, keyed by node ID.

## 2. Flowchart: the same with Mermaid's Markdown labels

Mermaid's own Markdown strings (a label in backticks inside the quotes) allow bold text and line breaks without HTML.

```mermaid
flowchart LR
    citations["`✅ **citations/**
    (10 ✅)`"]
    delta["`✅ **delta/**
    (39 ✅)`"]
    citations --> delta

    click citations href "https://nwilbert.github.io/pytest-given/dev/examples/self-report.html#tag=spec/citations" _blank
    click delta href "https://nwilbert.github.io/pytest-given/dev/examples/self-report.html#tag=delta" _blank
```

## 3. Sequence diagram: glyphs on messages, the link in a comment

Sequence messages take no `click`. So the citation's link would sit in a Mermaid comment right below its message: invisible to readers, read by `citations check` and `update`, which keep the glyph at the start of the message in line with it.

The hotel-booking example's *Cancel a Booking* story, drawn by hand:

```mermaid
sequenceDiagram
    actor guest as Alice
    participant booking as Booking
    actor system as Booking System

    guest->>booking: ✅ cancels
    %% cites https://nwilbert.github.io/pytest-given/dev/examples/hotel-booking.html#scenario=examples/hotel-booking/test_hotel_booking.py::test_cancel_booking
    system->>booking: ✅ refunds Payment for
    %% cites https://nwilbert.github.io/pytest-given/dev/examples/hotel-booking.html#scenario=examples/hotel-booking/test_hotel_booking.py::test_cancel_booking
    system->>guest: ✅ sends Confirmation to
    %% cites https://nwilbert.github.io/pytest-given/dev/examples/hotel-booking.html#scenario=examples/hotel-booking/test_hotel_booking.py::test_cancel_booking
    guest->>booking: 🔵 asks to rebook
    %% cites https://nwilbert.github.io/pytest-given/dev/examples/hotel-booking.html#scenario=examples/hotel-booking/test_hotel_booking.py::test_rebook_cancelled_booking

    link booking: Story in the report @ https://nwilbert.github.io/pytest-given/dev/examples/hotel-booking.html#view=stories&story=cancel-a-booking
```

The `link` line gives the *Booking* participant a menu entry into the report, the only clickable thing a sequence diagram offers.

## 4. Baseline that works today: a numbered diagram, citations below it

The diagram carries only numbers. The citations sit in an ordinary Markdown list under it, which `pytest-given citations check` already reads.

```mermaid
sequenceDiagram
    actor guest as Alice
    participant booking as Booking
    actor system as Booking System

    guest->>booking: (1) cancels
    system->>booking: (2) refunds Payment for
    system->>guest: (3) sends Confirmation to
    guest->>booking: (4) asks to rebook
```

1. ✅ [Cancelling a paid booking refunds it and notifies the guest](https://nwilbert.github.io/pytest-given/dev/examples/hotel-booking.html#scenario=examples/hotel-booking/test_hotel_booking.py::test_cancel_booking)
2. ✅ [Cancelling a paid booking refunds it and notifies the guest](https://nwilbert.github.io/pytest-given/dev/examples/hotel-booking.html#scenario=examples/hotel-booking/test_hotel_booking.py::test_cancel_booking)
3. ✅ [Cancelling a paid booking refunds it and notifies the guest](https://nwilbert.github.io/pytest-given/dev/examples/hotel-booking.html#scenario=examples/hotel-booking/test_hotel_booking.py::test_cancel_booking)
4. 🔵 [Rebooking restores a cancelled booking](https://nwilbert.github.io/pytest-given/dev/examples/hotel-booking.html#scenario=examples/hotel-booking/test_hotel_booking.py::test_rebook_cancelled_booking)

The whole story as one citation: 🔵 [Cancel a Booking](https://nwilbert.github.io/pytest-given/dev/examples/hotel-booking.html#view=stories&story=cancel-a-booking) (2 ✅ · 1 🔵)
