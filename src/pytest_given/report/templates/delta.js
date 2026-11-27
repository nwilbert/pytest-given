// --- The delta page ---
// The report's Alpine component with a Change filter beside the Status one,
// on each tab, and a Changed in filter under it on the Scenarios tab. Loaded
// after app.js, whose helpers it reuses; `__REPORT_DATA__` here holds one
// entry per listed scenario, keyed by its fragment (`removed=<before slug>`,
// or `scenario=<after slug>`), since a removed and an added scenario can share
// a slug, and one per term card, keyed by its card key.
function deltaApp() {
  const data = window.__REPORT_DATA__;
  const base = reportApp();
  // The changes, in the model's order, which the glyphs' keys keep.
  const changes = Object.keys(data.change_glyphs);
  const changeFacet = shownFacet(changes, data.scenarios, 'change');
  const { counts: changeCounts, present: changesPresent, allShown: allChangesShown } = changeFacet;
  // The changed parts, in the model's order, over a row per part a scenario
  // changed in: the facet counts one value per row.
  const partRows = data.scenarios.flatMap(s => s.changed_in.map(part => ({ part })));
  const partFacet = shownFacet(data.changed_parts, partRows, 'part');
  const { present: partsPresent, allShown: allPartsShown } = partFacet;
  const overrides = {
    shownChanges: allChangesShown(),
    shownParts: allPartsShown(),
    // The Glossary tab's own, as its search is: not in the URL.
    shownTermChanges: allChangesShown(),
    moduleChange(module) {
      return lookup(data.module_changes, module, null);
    },
    changeGlyph(change) {
      return data.change_glyphs[change];
    },
    _filterState() {
      return [
        ...base._filterState.call(this),
        ...changes.map(c => this.shownChanges[c]),
        ...data.changed_parts.map(part => this.shownParts[part]),
      ];
    },
    // Added and removed scenarios have no changed parts to hide them by.
    _matchesFilters(s, index, query) {
      return this.shownChanges[s.change]
        && (s.change !== 'changed' || s.changed_in.some(part => this.shownParts[part]))
        && base._matchesFilters.call(this, s, index, query);
    },
    // A narrowed Changed in filter words the changed entry by the fewer of
    // its checked and unchecked parts.
    _summaryParts() {
      const summary = base._summaryParts.call(this);
      const shownParts = partsPresent.filter(part => this.shownParts[part]);
      const hiddenParts = partsPresent.filter(part => !this.shownParts[part]);
      // No part checked shows no changed scenario, as the Changed pill off does.
      const anyPartShown = shownParts.length > 0;
      const shown = changesPresent.filter(c => this.shownChanges[c] && (c !== 'changed' || anyPartShown));
      if (shown.length === changesPresent.length && !hiddenParts.length) return summary;
      const changedWords = hiddenParts.length < shownParts.length
        ? 'changed in any part but ' + hiddenParts.join(' and ')
        : 'changed in ' + shownParts.join(' or ');
      const words = shown.map(c => (c === 'changed' && hiddenParts.length ? changedWords : c));
      return [words.length ? words.join(', ') : 'no changes', ...summary];
    },
    _unfilteredSummary() {
      return changesPresent.map(c => changeCounts[c] + ' ' + c).join(', ');
    },
    resetFilters() {
      base.resetFilters.call(this);
      this.shownChanges = allChangesShown();
      this.shownParts = allPartsShown();
    },
    _termFilterState() {
      return [...base._termFilterState.call(this), ...changes.map(c => this.shownTermChanges[c])];
    },
    _termMatches(row) {
      return this.shownTermChanges[row.change] && base._termMatches.call(this, row);
    },
    _resetTermFilters() {
      base._resetTermFilters.call(this);
      this.shownTermChanges = allChangesShown();
    },
    // A side's table previews into its own side's text; the one table of a
    // scenario whose table didn't change, into both.
    _previewSpans(rowEl, scope) {
      const spans = base._previewSpans.call(this, rowEl, scope);
      const side = rowEl.closest('[data-side]')?.dataset.side;
      if (!side) return spans;
      return spans.filter(span => span.closest('[data-side]')?.dataset.side === side);
    },
    init() {
      base.init.call(this);
      for (const key of ['shownChanges', 'shownParts']) {
        this.$watch(key, () => { if (!this._suppressHashWrite) this._writeHash('push'); });
      }
      alignSides();
      scrollTogether();
    },
    // A removed scenario is `#removed=` its before slug, any other
    // `#scenario=` its after slug.
    _scenarioTarget(params) {
      for (const key of ['removed', 'scenario']) {
        const value = params.get(key);
        if (!value) continue;
        const id = key + '=' + value;
        return { value, id: data.scenarios.some(s => s.id === id) ? id : null };
      }
      return null;
    },
    _readFacets(params, keep) {
      base._readFacets.call(this, params, keep);
      this.shownChanges = changeFacet.fromHash(params, 'change', keep);
      this.shownParts = partFacet.fromHash(params, 'changed-in', keep);
    },
    _hashParams() {
      const params = base._hashParams.call(this);
      changeFacet.writeHash(params, 'change', this.shownChanges);
      partFacet.writeHash(params, 'changed-in', this.shownParts);
      return params;
    },
  };
  // Copied by descriptor rather than spread: a spread would read every getter
  // once, here, and keep its value instead of the getter.
  const app = Object.defineProperties({},Object.getOwnPropertyDescriptors(base));
  return Object.defineProperties(app, Object.getOwnPropertyDescriptors(overrides));
}

// Side by side, a step, each of its attachments and a case each keep one line
// across both sides. Re-aligned when a side resizes (sub-steps or a payload
// opened, the window narrowed), every pair due in one frame: all resets, then
// all reads, then all writes, so the reads lay the page out once. A pair in a
// closed scenario waits for it to open, which resizes its body. The sides'
// sizes are read back after the writes, from the layout the frame needs
// anyway, so the resize the writes cause aligns nothing again (nor would a
// change that ends at that same size in that frame, which has nothing to
// realign). The offset sizes, not the bounding box: like the observer's
// border box, they leave out transforms.
function alignSides() {
  const pairsOf = new Map();
  const due = new Set();
  let queued = false;
  const observer = new ResizeObserver(entries => {
    for (const { target, borderBoxSize: [size] } of entries) {
      // Hidden: shown again as it was, it needs nothing.
      if (!size.inlineSize && !size.blockSize) continue;
      for (const pair of pairsOf.get(target)) {
        if (target === pair.body ? pair.waiting : !pair.holds(target, size)) due.add(pair);
      }
    }
    if (!due.size || queued) return;
    queued = true;
    requestAnimationFrame(() => {
      queued = false;
      alignPairs([...due]);
      due.clear();
    });
  });
  for (const sides of document.querySelectorAll('.delta-sides')) {
    const steps = sides.querySelectorAll(':scope > .delta-side-steps');
    const tables = sides.querySelectorAll(':scope > .delta-table .param-table');
    const body = sides.closest('.scenario-body-inner');
    const pairs = [];
    if (steps.length === 2) pairs.push(sidePair(body, [...steps], rowAligner));
    if (tables.length === 2) pairs.push(sidePair(body, [...tables], bandAligner));
    for (const pair of pairs) {
      for (const element of [...pair.sides, body]) {
        if (!pairsOf.has(element)) {
          pairsOf.set(element, []);
          observer.observe(element);
        }
        pairsOf.get(element).push(pair);
      }
    }
  }
}

// Too narrow for its column, each side's table scrolls, as does each side's
// panel of a changed attachment; the two scroll as one, so a case's two rows,
// or a line's two versions, show the same stretch, as diff tools do. A
// scroll this sets fires the other's handler, which skips that echo rather
// than set the first back: the narrower one's limit would cap the wider.
function scrollTogether() {
  const pairs = [];
  for (const sides of document.querySelectorAll('.delta-sides')) {
    pairs.push([...sides.querySelectorAll(':scope > .delta-table .param-table-scroll')]);
  }
  const panels = new Map();
  for (const panel of document.querySelectorAll('[data-scroll-pair]')) {
    const key = panel.dataset.scrollPair;
    if (!panels.has(key)) panels.set(key, []);
    panels.get(key).push(panel);
  }
  pairs.push(...panels.values());
  for (const scrollers of pairs) {
    if (scrollers.length !== 2) continue;
    const echoes = new Set();
    for (const [from, to] of [scrollers, [...scrollers].reverse()]) {
      from.addEventListener('scroll', () => {
        if (echoes.delete(from)) return;
        const left = Math.min(from.scrollLeft, to.scrollWidth - to.clientWidth);
        // Within a pixel nothing scrolls, so no echo would come to skip.
        if (Math.abs(to.scrollLeft - left) < 1) return;
        echoes.add(to);
        to.scrollLeft = left;
      }, { passive: true });
    }
  }
}

function sidePair(body, sides, aligner) {
  return {
    body,
    sides,
    aligner,
    waiting: true,
    sizes: new Map(),
    holds(side, size) {
      const kept = this.sizes.get(side);
      // Within a pixel: the offset sizes are rounded.
      return !!kept && Math.abs(kept.width - size.inlineSize) < 1
        && Math.abs(kept.height - size.blockSize) < 1;
    },
  };
}

function alignPairs(pairs) {
  const open = pairs.filter(pair => {
    pair.waiting = !pair.body.parentElement.classList.contains('expanded');
    return !pair.waiting;
  });
  const aligners = open.map(pair => pair.aligner(...pair.sides));
  const reads = aligners.map(aligner => aligner?.read());
  aligners.forEach((aligner, i) => { if (reads[i]) aligner.write(reads[i]); });
  for (const pair of open) {
    pair.sizes = new Map(pair.sides.map(side => [side, { width: side.offsetWidth, height: side.offsetHeight }]));
  }
}

// Each row's line starts level on both sides, the higher one pushed down, and
// a hatched gap is as tall as the step it stands in for. Every position is
// read before any is written: a push moves every line below it on its side
// by as much, which the running shift accounts for. Rows inside closed
// sub-steps take no room and are left out, alike on both sides. A phase's
// first step shares its line with the keyword, which is pushed along.
// Building the aligner resets the rows; null when they don't pair up.
function rowAligner(before, after) {
  const shown = side => [...side.querySelectorAll('[data-row]')]
    .filter(row => !row.parentElement.closest('.step-expand:not(.expanded)'));
  const pairs = zip(shown(before), shown(after));
  if (!pairs) {
    console.assert(false, 'delta steps have unequal rows', before, after);
    return null;
  }
  const keyword = row => {
    const block = row.closest('.phase-block');
    return block?.querySelector('[data-row]') === row ? block.querySelector(':scope > .phase-label') : null;
  };
  for (const row of pairs.flat()) {
    row.style.paddingTop = '';
    row.style.height = '';
    const label = keyword(row);
    if (label) label.style.paddingTop = '';
  }
  return {
    // Null for a hidden scenario.
    read: () => before.getClientRects().length
      ? pairs.map(pair => pair.map(row => row.getBoundingClientRect()))
      : null,
    write(boxes) {
      const shift = [0, 0];
      pairs.forEach((pair, i) => {
        const tops = boxes[i].map((box, side) => box.top + shift[side]);
        const level = Math.max(...tops);
        pair.forEach((row, side) => {
          const push = level - tops[side] >= 0.5 ? level - tops[side] : 0;
          if (push) {
            row.style.paddingTop = `${push}px`;
            const label = keyword(row);
            if (label) label.style.paddingTop = `${push}px`;
          }
          shift[side] += push;
          if (!row.classList.contains('delta-gap')) return;
          // Box-sized: the gap's height holds its push.
          const height = boxes[i][1 - side].height;
          row.style.height = `${push + height}px`;
          shift[side] += height - boxes[i][side].height;
        });
      });
    },
  };
}

// The two sides' rows by position, each pair the same row; null when they
// don't pair up.
function zip(before, after) {
  if (before.length !== after.length) return null;
  if (before.some((row, i) => row.dataset.row !== after[i].dataset.row)) return null;
  return before.map((row, i) => [row, after[i]]);
}

// Each band (the header, or a case with its error and payload rows) grows its
// last row on the shorter side by the difference. Building the aligner resets
// the rows; null when the bands don't pair up.
function bandAligner(before, after) {
  const beforeBands = before.querySelectorAll('[data-band]');
  const afterBands = after.querySelectorAll('[data-band]');
  // The template gives both tables a band per row; anything else can't be paired.
  if (beforeBands.length !== afterBands.length) {
    console.assert(false, 'delta tables have unequal bands', before, after);
    return null;
  }
  const pairs = [...beforeBands].map((band, i) => [band, afterBands[i]]);
  const lastRows = pairs.map(pair => pair.map(band => band.rows[band.rows.length - 1]));
  for (const row of lastRows.flat()) row.style.height = '';
  return {
    read: () => before.getClientRects().length
      ? {
        bands: pairs.map(pair => pair.map(band => band.getBoundingClientRect().height)),
        rows: lastRows.map(rows => rows.map(row => row.getBoundingClientRect().height)),
      }
      : null,
    write({ bands, rows }) {
      bands.forEach(([beforeHeight, afterHeight], i) => {
        const gap = Math.abs(beforeHeight - afterHeight);
        if (gap < 0.5) return;
        const shorter = beforeHeight < afterHeight ? 0 : 1;
        lastRows[i][shorter].style.height = `${rows[i][shorter] + gap}px`;
      });
    },
  };
}
