# Spike: stories drawn as sequence diagrams

Throwaway examples, to see how a story from the hotel-booking example reads as a Mermaid sequence diagram. A spike script generated both diagrams from `examples/hotel-booking/hotel-booking-data.json` and the story coverage that `pytest-given coverage` prints. No pytest-given code writes them yet.

[story-sequence-report.html](story-sequence-report.html) is a copy of the hotel-booking report with each story's diagram above its sentence list in the Stories view. Open it locally: GitHub shows an HTML file as source. It loads Mermaid from a CDN, so it needs a network connection. Clicking a message highlights its sentence, like clicking the sentence row does.

How a story becomes a diagram:

- Each distinct term in the story gets a lifeline, in order of first appearance. A term whose glossary kind is actor is drawn as an actor.
- Each clause becomes a message from its first part to its last part. The label is the sentence number, the coverage glyph and the words between the two parts.
- A sentence with several clauses becomes a `par` block.
- The glyph shows the worst status among the scenarios pinned to the sentence, in the order failed, error, xfailed, passed, skipped. 🟠 marks a sentence no scenario pins.

Where the mapping strains:

- Each instance gets its own lifeline, so "Room" and "Deluxe Suite" are two columns for one term.
- "loyalty points" gets a column for a single message.
- A term in the middle of a clause, like Alice in "adds Alice to", appears only in the label.

Compare form 3 in [mermaid-citations.md](mermaid-citations.md), the same Cancel a Booking story drawn by hand with citations.

## Cancel a Booking

```mermaid
sequenceDiagram
    actor p0 as Alice
    participant p1 as Booking
    actor p2 as Booking System
    p0->>p1: 1 ✅ cancels
    p2->>p1: 2 ✅ refunds Payment for
    p2->>p0: 3 ✅ sends Confirmation to
    p0->>p1: 4 🔵 asks to rebook
```

## Book a Group Trip

```mermaid
sequenceDiagram
    actor p0 as Carol
    participant p1 as Room
    participant p2 as Deluxe Suite
    participant p3 as Booking
    actor p4 as Booking System
    actor p5 as Alice
    actor p6 as Bob
    participant p7 as loyalty points
    p0->>p1: 1 ✅ searches for
    p0->>p2: 2 ✅ selects
    par
        p0->>p3: 3 ❌ adds Alice to
    and
        p0->>p3: 3 ❌ adds Bob to
    end
    p0->>p3: 4 ❌ submits Payment for
    p4->>p3: 5 ✅ confirms
    par
        p4->>p5: 6 ✅ sends Confirmation to
    and
        p4->>p6: 6 ✅ sends Confirmation to
    end
    p0->>p7: 7 🟠 redeems
    par
        p5->>p2: 8 ✅ checks in to
    and
        p6->>p2: 8 ✅ checks in to
    end
```
