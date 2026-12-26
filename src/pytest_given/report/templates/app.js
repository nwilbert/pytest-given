// --- Hash helpers ---
function parseHash() {
  return new URLSearchParams(window.location.hash.slice(1));
}

function serializeHash(params, mode = 'push') {
  const qs = params.toString();
  const newHash = qs ? '#' + qs : '';
  // No-op when the hash is unchanged: avoids spurious history entries and
  // breaks the readHash -> watcher -> writeHash feedback loop.
  if (newHash === window.location.hash) return;
  const url = qs ? '#' + qs : window.location.pathname + window.location.search;
  if (mode === 'replace') history.replaceState(null, '', url);
  else history.pushState(null, '', url);
}

// The report's views in tab order, as `tab_visibility` decides them; the
// page opens on the first.
function reportViews() {
  return window.__REPORT_DATA__.views;
}

function deserializeView(params) {
  // Gated on the tab existing: a stale `#view=glossary` would otherwise open
  // a view the report doesn't have, with no tab bar left to leave by.
  const v = params.get('view');
  return reportViews().includes(v) ? v : reportViews()[0];
}

function deserializeStory(params) {
  const s = params.get('story');
  const ids = window.__REPORT_DATA__.story_ids || [];
  if (s && ids.includes(s)) return s;
  // A sentence filter names the story it came from. A pasted `#sentence-filter=`
  // link carries no `story=` (the Scenarios view doesn't write one), so read it
  // from the filter — otherwise the Stories tab opens on an unrelated story.
  const fromFilter = (params.get('sentence-filter') || '').split(':')[0];
  if (ids.includes(fromFilter)) return fromFilter;
  return ids[0] || null;
}

// A filter over one field's values: what the rows hold, and which values show.
function shownFacet(values, rows, field) {
  const counts = Object.fromEntries(values.map(v => [v, 0]));
  for (const row of rows) counts[row[field]] += 1;
  const present = values.filter(v => counts[v] > 0);
  const allShown = () => Object.fromEntries(values.map(v => [v, true]));
  return {
    counts,
    present,
    allShown,
    // `keep` drops and reports a value this report doesn't hold; a link whose
    // every value is dropped shows all rather than none. An empty value is
    // what `writeHash` writes for none shown.
    fromHash(params, name, keep) {
      if (!params.has(name)) return allShown();
      const named = params.get(name).split(',').filter(Boolean);
      const known = keep(name, named, v => values.includes(v));
      if (named.length && !known.length) return allShown();
      return Object.fromEntries(values.map(v => [v, known.includes(v)]));
    },
    // In the URL only when it narrows what the rows hold.
    writeHash(params, name, shown) {
      const on = present.filter(v => shown[v]);
      if (on.length !== present.length) params.set(name, on.join(','));
    },
  };
}

// Own keys only: these are read from the URL fragment, and a bare `map[key]`
// answers `#term-filter=toString` with a function off Object.prototype.
function lookup(map, key, fallback) {
  return Object.hasOwn(map, key) ? map[key] : fallback;
}

// Each recorded time in the viewer's zone, a tooltip's naming the zone. The
// page keeps the time at its recorded offset where the browser cannot read it.
function showLocalTimes(root) {
  root.querySelectorAll('time[data-local-time]').forEach(el => {
    const when = new Date(el.dateTime);
    if (isNaN(when)) return;
    const timeOptions = { hour: '2-digit', minute: '2-digit', hour12: false };
    if (el.dataset.localTime === 'zoned') timeOptions.timeZoneName = 'short';
    el.textContent = when.toLocaleDateString('en-US', { month: 'short', day: 'numeric', year: 'numeric' })
      + ' at ' + when.toLocaleTimeString('en-US', timeOptions);
  });
}

// A citation template alternates literal text and slot names. The row is
// `template_row`'s: glyph, fragment, title, the summary, and the HTML title,
// the last two left out when empty or matching.
function fillCitation(template, row) {
  const [glyph, fragment, title, summary = '', htmlTitle = title] = row;
  const slots = { glyph, fragment, title, html_title: htmlTitle, summary };
  return template.map((part, position) => (position % 2 ? slots[part] : part)).join('');
}

// Places a fixed-position `el` `gap` px above or below the `anchor` rect, on
// the side it prefers unless the viewport cuts it off there, and at `left`
// kept inside the viewport.
function placeBeside(el, anchor, { left, gap, below }) {
  const margin = 6;
  const box = el.getBoundingClientRect();
  const under = anchor.bottom + gap;
  const over = anchor.top - box.height - gap;
  const fitsUnder = under + box.height <= window.innerHeight - margin;
  const top = below ? (fitsUnder ? under : over) : (over < margin ? under : over);
  el.style.left = Math.max(margin, Math.min(left, window.innerWidth - box.width - margin)) + 'px';
  el.style.top = top + 'px';
}

function markCopyMenuClosed(trigger) {
  trigger.classList.remove('copy-menu-open');
  trigger.setAttribute('aria-expanded', 'false');
}

// `#scenario=` takes any name `html_renderer._scenario_names` maps, matched
// as given: the value arrives decoded from the fragment.
function scenarioFromParam(value) {
  return lookup(window.__REPORT_DATA__.scenario_names || {}, value, null);
}

// --- Alpine app ---
// Buckets for scenarios with nothing on an axis. Both are selectable filters,
// so the tokens have to survive a URL: a leading '!' cannot start a term id
// (they are slugs) and is implausible as a tag.
const NO_TERMS = '!no-terms';
const NO_TAGS = '!untagged';

// Sidebar width bounds, in CSS px. The floor is where a suite row still fits
// a segment plus its count; the ceiling keeps the scenario column the wider of
// the two. `aria-valuemin` / `aria-valuemax` on the handle repeat these.
const SIDEBAR_MIN = 180;
const SIDEBAR_MAX = 480;
const SIDEBAR_DEFAULT = 260;
const clampSidebar = w => Math.min(SIDEBAR_MAX, Math.max(SIDEBAR_MIN, Math.round(w)));

// --- Theme ---
// The head script in report.html.j2 painted the page before Alpine loaded and
// owns the mechanism; this side only mirrors its `choice` for the toggle and
// calls its `set`.
const theme = window.__REPORT_THEME__;

// Two browse axes are trees: a suite's segments, and tags split on '/'. A
// filter on either selects its own key and everything below it — `tests`
// takes `tests › unit`, `ticket` takes `ticket/ABC-123`. A suite's key is its
// segments joined by `model.SUITE_SEP`, which no segment holds.
const TAG_SEP = '/';
function underPrefix(key, filter, sep) {
  return key === filter || key.startsWith(filter + sep);
}

// Every prefix of a key, the key itself included: `a.b.c` -> a, a.b, a.b.c.
function prefixesOf(key, sep) {
  const parts = key.split(sep);
  return parts.map((_, i) => parts.slice(0, i + 1).join(sep));
}

// Segments every suite shares carry no information — `tests` above every
// suite is a row and an indent that say nothing. Never eats a suite's last
// segment, or a lone suite would render nameless. Tags get no such stripping:
// a shared tag prefix is a heading the author wrote on purpose.
function commonDepth(suites) {
  if (!suites.length) return 0;
  const first = suites[0];
  let i = 0;
  while (i < first.length - 1
         && suites.every(parts => parts.length > i + 1 && parts[i] === first[i])) i++;
  return i;
}

function reportApp() {
  // The slim projection `app_data.app_data` emits, not the whole report.
  const data = window.__REPORT_DATA__;
  const SUITE_SEP = data.suite_sep;
  const storyIds = data.story_ids || [];
  const glossaryTerms = (data.glossary && data.glossary.terms) || [];
  // Scenario -> story -> covered sentence ids, and sentence key -> its label.
  // The story markup paints the prose as pills, unreadable as a filter label.
  const scenarioSentences = data.scenario_sentences || {};
  const sentenceLabels = data.sentence_labels || {};
  const hasGlossary = glossaryTerms.length > 0;
  const expandableTermIds = new Set(data.expandable_term_ids || []);
  const suiteKeys = new Map(data.scenarios.map(s => [s, s.suite.join(SUITE_SEP)]));
  const allSuites = [...new Map(data.scenarios.map(s => [suiteKeys.get(s), s.suite])).values()];
  // Term id -> canonical display name, for the Terms browse axis.
  const termNames = {};
  for (const t of glossaryTerms) termNames[t.id] = t.canonical;
  // Term id -> the term itself, for the hover tooltip. Looked up by id rather
  // than carried on every ref: a term used N times would otherwise repeat its
  // whole definition N times in the markup.
  const termsById = new Map(glossaryTerms.map((t) => [t.id, t]));
  // The section keys a `section=` link may select, none unless the glossary
  // is sectioned.
  const knownSections = new Set(glossaryTerms.map(t => t.section_key).filter(Boolean));
  const sectioned = knownSections.size > 0;
  const termScenarios = data.term_scenarios || {};
  // termScenarios is term -> scenarios; the sidebar needs the inverse.
  const scenarioTerms = {};
  for (const [termId, ids] of Object.entries(termScenarios)) {
    for (const sid of ids) (scenarioTerms[sid] || (scenarioTerms[sid] = [])).push(termId);
  }
  // Filtering is the hot path: six Alpine effects rescan every scenario per
  // filter change, so anything derivable once is derived here.
  const searchHaystacks = data.scenarios.map(
    s => (s.search_text + ' ' + s.tags.join(' ')).toLowerCase(),
  );
  // Every status in filter order, labelled as the Markdown report words them.
  const STATUS_LABELS = data.status_labels;
  const STATUSES = Object.keys(STATUS_LABELS);
  const statusFacet = shownFacet(STATUSES, data.scenarios, 'status');
  const { counts: statusCounts, present: statusesPresent, allShown: allStatusesShown } = statusFacet;
  const suiteSkipDepth = commonDepth(allSuites);
  function termLabel(id) {
    if (id === NO_TERMS) return 'no terms';
    // Term ids are slugs ('markdown-glossary'); the report speaks canonical
    // names ('Markdown glossary'). Falls back to the id for an unknown term.
    return lookup(termNames, id, id);
  }
  function tagLabel(tag) {
    return tag === NO_TAGS ? 'untagged' : tag;
  }
  // The browse axes. A node counts scenarios, not keys — a scenario tagged
  // `ticket/A` and `ticket/B` is one row under `ticket` — so `reach` lists
  // once per scenario every key it counts under: each of its own keys and
  // every prefix of them. Term ids are slugs and never split, so the same
  // tree renders them flat. Whether an axis nests at all is read off the
  // whole report, not the filtered rows: the chevron gutter would otherwise
  // shift every label as a filter hides the last branch.
  const reachOf = (keys, sep) => [...new Set(keys.flatMap(key => prefixesOf(key, sep)))];
  const axes = {
    suites: {
      sep: SUITE_SEP, skip: suiteSkipDepth, label: name => name,
      reach: data.scenarios.map(s => prefixesOf(suiteKeys.get(s), SUITE_SEP)),
      nests: allSuites.some(segments => segments.length > suiteSkipDepth + 1),
    },
    tags: {
      sep: TAG_SEP, skip: 0, label: tagLabel,
      reach: data.scenarios.map(s => reachOf(s.tags.length ? s.tags : [NO_TAGS], TAG_SEP)),
      nests: data.scenarios.some(s => s.tags.some(tag => tag.includes(TAG_SEP))),
    },
    terms: {
      sep: TAG_SEP, skip: 0, label: termLabel,
      reach: data.scenarios.map(s => lookup(scenarioTerms, s.id, [NO_TERMS])),
      nests: false,
    },
  };
  // What a link may still filter on: every key a browse row selects.
  const knownTags = new Set(axes.tags.reach.flat());
  const knownSuites = new Set(axes.suites.reach.flat());
  // Closure variables, not state: writing one from inside a reactive effect
  // that also reads it would re-trigger that effect.
  let visibleCache = null;
  let termCountCache = null;
  // One row per Glossary card, keyed by its term: what the filters and the
  // group counts read, and what a `#term=` link may open. The search matches
  // the name and the avoided words, one per line, so a query never matches
  // across two of them. The delta page ships its own, a row per card.
  const termRows = data.term_rows || glossaryTerms.map(t => ({
    key: t.id,
    kind: t.kind || 'uncategorized',
    section: t.section_key,
    defined: t.definition !== null && t.definition !== undefined,
    search: [t.canonical, ...t.avoid].join('\n').toLowerCase(),
  }));
  const termRowsByKey = new Map(termRows.map(row => [row.key, row]));
  // The shared copy menu, and the button it is open for, or null.
  let copyMenu = null;
  let copyMenuTrigger = null;
  return {
    search: '',
    // Suites is the only axis every report has: a run may carry no tags and
    // no glossary, but every scenario has a suite. So it leads the segments
    // and opens by default, and no report can open on an empty browse tree.
    view: 'suites',
    mainView: reportViews()[0],
    // How the browse tree orders its groups. Ephemeral like `view` above —
    // the hash carries filters, which change what you see, not the order.
    sortBy: 'name',
    // Applied as `--sidebar-w` on <body>, so one drag resizes all three views'
    // sidebars. Deliberately not in the hash with the filters: a width is a
    // property of the window it is read in, not of the view a link points at,
    // and it would otherwise travel to whoever the link is shared with.
    sidebarWidth: SIDEBAR_DEFAULT,
    // What the toggle highlights, so the control agrees with the paint.
    themeChoice: theme.choice,
    selectedStory: storyIds[0] || null,
    glossarySearch: '',
    glossaryKindFilter: { actor: true, object: true, activity: true, uncategorized: true },
    glossaryDefinitionFilter: 'all',
    // 'section', 'kind' or 'flat': the grouping the tab opens in, as the
    // template renders it. Not in the hash, as the kind checkboxes are not.
    glossaryGrouping: document.getElementById('view-glossary')?.dataset.grouping || 'kind',
    // Section keys, OR-ed. Only ever non-empty in the Section grouping.
    sectionFilters: [],
    expandedTerms: {},
    shownStatuses: allStatusesShown(),
    expandedGroups: {},
    expandedSteps: {},
    expandedAttachments: {},
    // The image the viewer shows, its own size, whether the window shrinks it
    // and whether it is shown at full size instead.
    imageView: { label: '', width: 0, height: 0, shrunk: false, full: false },
    expandedScenarios: {},
    expandedTags: {},
    tagFilters: [],
    termFilters: [],
    suiteFilter: null,
    // '<story id>:<sentence id>', set by the jump from a story sentence.
    // Single-select: every jump replaces the last, so a second one could
    // never be selected.
    sentenceFilter: null,
    _suppressHashWrite: false,
    // The parts of an arriving link this report no longer has, as
    // `{ kind, value }`; null once the snackbar naming them closes.
    staleLink: null,
    highlightedSentences: {},
    // Presence sets: `delete` rather than `= false` keeps the matching
    // "is anything open?" getters a plain key count.
    _toggle(map, key) {
      if (map[key]) delete map[key];
      else map[key] = true;
    },
    get anySentencesHighlighted() {
      return Object.keys(this.highlightedSentences).length > 0;
    },
    toggleSentenceHighlight(id) {
      this._toggle(this.highlightedSentences, id);
    },
    clearSentenceHighlights() {
      this.highlightedSentences = {};
    },
    // Sentence ids are per-story ints, so a highlight cannot travel. Cleared
    // here rather than in a `selectedStory` watcher, which would fire after
    // `_readHash` had set story and highlights together and undo the second.
    selectStory(id) {
      if (this.selectedStory === id) return;
      this.selectedStory = id;
      this.highlightedSentences = {};
    },
    // A Stories-view slot borrows its card from the Scenarios view rather than
    // the page rendering each scenario again per story; Alpine initializes the
    // fresh clones on insertion, under the story's own open-state maps.
    fillStoryCards() {
      if (this.mainView !== 'stories' || !this.selectedStory) return;
      const story = document.querySelector(
        `#view-stories .view-main > [data-story-id="${CSS.escape(this.selectedStory)}"]`,
      );
      if (!story) return;
      // Two stories can list one scenario, so the id prefix names the story.
      const prefix = `story-${this.selectedStory}-`;
      for (const slot of story.querySelectorAll('[data-clone-of]:not([data-filled])')) {
        const card = document.getElementById('scenario-' + slot.dataset.cloneOf);
        const header = card.querySelector(':scope > .scenario-header').cloneNode(true);
        const body = card.querySelector(':scope > .scenario-body').cloneNode(true);
        for (const part of [header, body]) this._prepareClone(part, prefix);
        slot.prepend(header);
        slot.append(body);
        slot.dataset.filled = '';
      }
    },
    // A clone copies the original's DOM as it stands, including what the hover
    // handlers wrote into it imperatively, which nothing would undo on the copy.
    _prepareClone(part, prefix) {
      for (const el of [part, ...part.querySelectorAll('[id], [aria-controls]')]) {
        if (el.id) el.id = prefix + el.id;
        const controls = el.getAttribute('aria-controls');
        if (controls) el.setAttribute('aria-controls', prefix + controls);
      }
      this._clearParamHighlight(part);
      this._restoreTokens(part);
      this._clearPhaseOutline(part);
      // Likewise the tick a copy just set, which the copy's timer clears only
      // on the original.
      part.querySelectorAll('.anchor-copied').forEach(el => el.classList.remove('anchor-copied'));
      part.querySelectorAll('.copy-menu-open').forEach(markCopyMenuClosed);
      // A tag here shows the active filter but toggles nothing, so it is not
      // announced as a pressed toggle. Dropped before Alpine sees the clone.
      part.querySelectorAll('.scenario-tag').forEach(el => {
        el.removeAttribute(':aria-pressed');
        el.removeAttribute('aria-pressed');
      });
    },
    // Story-view scenario cards filter on the selected sentences: a card stays
    // visible when nothing is selected, or when it covers ANY selected sentence.
    sentenceSelectionMatches(coveredIds) {
      if (!this.anySentencesHighlighted) return true;
      return coveredIds.some(id => this.highlightedSentences[id]);
    },
    // Whether a term's card survives the search and definition filters. The
    // section selection and the kind checkboxes hide whole groups instead.
    termShown(key) {
      return this._termMatches(termRowsByKey.get(key));
    },
    // One rule for a card's own visibility and its group's count, which have
    // to agree. `row` is a `termRows` row.
    _termMatches(row) {
      const definitions = this.glossaryDefinitionFilter;
      if (definitions !== 'all' && (definitions === 'defined') !== row.defined) return false;
      const query = this.glossarySearch.toLowerCase();
      return !query || row.search.includes(query);
    },
    // Terms of one group surviving the search and definition filters, keyed
    // by grouping, then by kind or section key. The headings and their counts
    // are Jinja-rendered report totals, so without this a search matching
    // nothing leaves them standing over an empty page.
    visibleTermCount(grouping, key) {
      const counts = this._termCounts();
      return (grouping === 'section' ? counts.section.get(key) : counts.kind[key]) || 0;
    },
    // One pass per filter change, not one per group heading. Cached as
    // `_visible` is, and for the same reason. Sections count in a Map: a
    // section name is free text, and could be `constructor`.
    _termCounts() {
      const key = this._termFilterState().join('\u0000');
      if (termCountCache && termCountCache.key === key) return termCountCache.value;
      const counts = { kind: {}, section: new Map() };
      for (const row of termRows) {
        if (!this._termMatches(row)) continue;
        counts.kind[row.kind] = (counts.kind[row.kind] || 0) + 1;
        if (row.section) counts.section.set(row.section, (counts.section.get(row.section) || 0) + 1);
      }
      termCountCache = { key, value: counts };
      return counts;
    },
    _termFilterState() {
      return [this.glossarySearch, this.glossaryDefinitionFilter];
    },
    visibleTermLabel(grouping, key) {
      const n = this.visibleTermCount(grouping, key);
      return n + (n === 1 ? ' term' : ' terms');
    },
    get anyTermsVisible() {
      const counts = this._termCounts();
      if (this.glossaryGrouping === 'section') {
        return [...counts.section.keys()].some(key => this.sectionShown(key));
      }
      return ['actor', 'object', 'activity', 'uncategorized']
        .some(k => this.glossaryKindFilter[k] && counts.kind[k] > 0);
    },
    sectionShown(key) {
      return !this.sectionFilters.length || this.sectionFilters.includes(key);
    },
    toggleSectionFilter(key) {
      this.sectionFilters = this.sectionFilters.includes(key)
        ? this.sectionFilters.filter(other => other !== key)
        : [...this.sectionFilters, key];
    },
    // The URL carries the selection but not the grouping, so the Kind
    // grouping clears it for the two to agree. Its watcher adds the history
    // entry, and only when there was a selection to clear.
    setGlossaryGrouping(grouping) {
      this.glossaryGrouping = grouping;
      if (grouping === 'kind' && this.sectionFilters.length) this.sectionFilters = [];
    },
    // The Kind grouping of a sectioned glossary borrows its cards from the
    // Section grouping, as a Stories-view slot borrows a scenario card. A
    // clone keeps `data-term-id`, so a card expanded in one grouping stays
    // expanded in the other.
    fillKindCards() {
      if (this.glossaryGrouping !== 'kind') return;
      for (const slot of document.querySelectorAll('#view-glossary [data-term-clone-of]:not([data-filled])')) {
        const card = document.getElementById('term-' + slot.dataset.termCloneOf).cloneNode(true);
        this._prepareClone(card, 'kind-');
        slot.append(card);
        slot.dataset.filled = '';
      }
    },
    get anyTermsExpanded() {
      return Object.keys(this.expandedTerms).length > 0;
    },
    toggleAllTerms() {
      const expand = !this.anyTermsExpanded;
      // A card without a references panel has nothing to open.
      if (expand) {
        expandableTermIds.forEach(id => { this.expandedTerms[id] = true; });
      } else {
        this.expandedTerms = {};
      }
    },
    get filterSummary() {
      // An em space: this lands in one x-text, so the gap has to be a character.
      const parts = this._summaryParts();
      if (parts.length) return parts.join('\u2003');
      // Term/tag/suite filters each have their own removable chip, so they
      // are not repeated here — but they do suppress the unfiltered summary.
      return this._chipped() ? '' : this._unfilteredSummary();
    },
    // The delta page breaks its count down by change instead.
    _unfilteredSummary() {
      return 'All Scenarios';
    },
    _summaryParts() {
      const parts = [];
      const shown = statusesPresent.filter(s => this.shownStatuses[s]);
      if (shown.length !== statusesPresent.length) {
        parts.push(shown.length ? shown.map(s => STATUS_LABELS[s]).join(', ') : 'no statuses');
      }
      if (this.search) parts.push('"' + this.search + '"');
      return parts;
    },
    _chipped() {
      return this.termFilters.length || this.tagFilters.length
        || this.suiteFilter || this.sentenceFilter;
    },
    get counts() {
      return statusCounts;
    },
    get filteredCount() {
      return this._visible().size;
    },
    // Computed once per filter change instead of once per reader. Reading the
    // filter state here still registers each caller's reactive dependencies;
    // the cache only stops the O(n) scan repeating within one pass. The array
    // filters compare by identity — both are replaced, never mutated.
    _visible() {
      const state = this._filterState();
      if (visibleCache && visibleCache.state.every((v, i) => v === state[i])) {
        return visibleCache.value;
      }
      const query = this.search.toLowerCase();
      const value = new Set();
      for (let i = 0; i < data.scenarios.length; i++) {
        if (this._matchesFilters(data.scenarios[i], i, query)) value.add(i);
      }
      visibleCache = { state, value };
      return value;
    },
    // Every value `_matchesFilters` reads: what the cache above keys on.
    _filterState() {
      return [
        ...STATUSES.map(s => this.shownStatuses[s]),
        this.suiteFilter, this.sentenceFilter, this.search,
        this.tagFilters, this.termFilters,
      ];
    },
    // Every axis renders as the same flat list of rows carrying their own
    // `depth`, so one template serves all three; only interior rows have
    // children to expand. Whether the axis nests at all decides the chevron
    // gutter: a flat list keeps none, one hierarchical key gives every row
    // the spacer so leaves align.
    get groups() {
      return this._treeRows(axes[this.view], this._activeFilters());
    },
    get groupsNest() {
      return axes[this.view].nests;
    },
    // The selected keys on the current axis, as a list even for the
    // single-select suite axis, so the tree and its active check read one
    // shape.
    _activeFilters() {
      if (this.view === 'terms') return this.termFilters;
      if (this.view === 'tags') return this.tagFilters;
      return this.suiteFilter ? [this.suiteFilter] : [];
    },
    // A path tree, flattened depth-first into rows. A row is visible only
    // while every ancestor is expanded, so collapsing a node hides the
    // subtree without rebuilding it. `skip` drops leading segments from every
    // row (suite depth comes from every suite in the report, not the
    // filtered subset: selecting an outer suite narrows the tree to it, and a
    // prefix recomputed from that subset would strip the selected row itself
    // out of view); `filters` are the active prefix filters.
    _treeRows({ sep, skip, reach, label }, filters) {
      const counts = {};
      for (const i of this._visible()) {
        for (const id of reach[i]) counts[id] = (counts[id] || 0) + 1;
      }
      const root = {};
      for (const id of Object.keys(counts)) {
        let node = root;
        const prefixes = prefixesOf(id, sep);
        const names = id.split(sep);
        for (let i = skip; i < prefixes.length; i++) {
          const key = prefixes[i];
          node = (node[key] || (node[key] = { __id: key, __name: names[i], __kids: {} })).__kids;
        }
      }
      const rows = [];
      const walk = (kids, depth, visible) => {
        const level = Object.values(kids).map(node => ({
          node, id: node.__id, name: label(node.__name), depth,
          hasChildren: Object.keys(node.__kids).length > 0, count: counts[node.__id],
          bucket: node.__id === NO_TAGS || node.__id === NO_TERMS,
        }));
        for (const row of this._ordered(level, filters)) {
          if (visible) rows.push(row);
          // A node on the path to a selected one opens whether or not it was
          // expanded by hand, so the selected row is never stranded inside a
          // collapsed ancestor — on a `#suite=` or `#tag=` deep link there
          // was no chance to expand it, and after a click it must stay
          // visible to be clicked again.
          const onPath = filters.some(filter => filter.startsWith(row.id + sep));
          walk(row.node.__kids, depth + 1,
               visible && (!!this.expandedGroups[row.id] || onPath));
        }
      };
      walk(root, 0, true);
      return rows.map(({ node, ...row }) => row);
    },
    // Selected groups pin to the top so what you filtered by stays in view:
    // arriving from the Glossary tab, the term you came for is the first row
    // rather than somewhere down the list. Below the pin the sort toggle
    // decides, with ties alphabetical so the order stays stable. The bucket
    // of scenarios with no tags or no terms is not one of them, so it sits
    // last whatever the sort, set apart from the real ones.
    _ordered(rows, filters) {
      const byCount = this.sortBy === 'count';
      return rows.sort((a, b) =>
        a.bucket - b.bucket
        || (filters.includes(a.id) ? 0 : 1) - (filters.includes(b.id) ? 0 : 1)
        || (byCount ? b.count - a.count : 0)
        || a.name.localeCompare(b.name));
    },
    // Called from `_visible` alone. `index` addresses the precomputed
    // haystack; `query` is the search box, lowercased once by the caller.
    _matchesFilters(s, index, query) {
      if (!this.shownStatuses[s.status]) return false;
      // A scenario has exactly one suite, so this axis is single-select. The
      // filter is a path prefix, not an exact id: selecting an outer suite in
      // the browse tree takes everything under it.
      if (this.suiteFilter && !underPrefix(suiteKeys.get(s), this.suiteFilter, SUITE_SEP)) {
        return false;
      }
      // Tags and terms are set-valued, so several of them narrow with AND:
      // the scenario must carry every selected one, not any of them. A tag
      // filter is a prefix like the suite filter, met by any tag under it.
      for (const tag of this.tagFilters) {
        if (tag === NO_TAGS) {
          if (s.tags.length) return false;
        } else if (!s.tags.some(own => underPrefix(own, tag, TAG_SEP))) return false;
      }
      // Read off the scenario's own term list, not the term's scenario list:
      // one index either way, but a term names thousands of scenarios and a
      // scenario a handful, and the long side made the pass quadratic.
      if (this.termFilters.length) {
        const own = lookup(scenarioTerms, s.id, []);
        for (const termId of this.termFilters) {
          if (termId === NO_TERMS) {
            if (own.length) return false;
          } else if (!own.includes(termId)) {
            return false;
          }
        }
      }
      if (this.sentenceFilter) {
        const [storyId, sentenceId] = this.sentenceFilter.split(':');
        const covered = (scenarioSentences[s.id] || {})[storyId] || [];
        if (!covered.includes(Number(sentenceId))) return false;
      }
      if (query && !searchHaystacks[index].includes(query)) return false;
      return true;
    },
    toggleGroup(name) {
      this._toggle(this.expandedGroups, name);
    },
    // Pointer capture on the handle keeps the drag alive over the iframe-free
    // but text-heavy main column, and delivers the release even if the pointer
    // leaves the window. The listeners live on the handle for the same reason.
    startSidebarResize(event) {
      // Primary button only: a right-click drags the sidebar *and* opens the
      // context menu, whose swallowed release can leave the drag live.
      if (event.button !== 0) return;
      // preventDefault stops the drag from placing a caret or starting a text
      // selection — but it also suppresses the focus a click would otherwise
      // give a tabindex'd element, which left the arrow keys dead for anyone
      // who grabbed the seam and then reached for the keyboard. So focus it
      // here, rather than depending on a default we just declined.
      event.preventDefault();
      const handle = event.currentTarget;
      handle.focus();
      const startX = event.clientX;
      const startWidth = this.sidebarWidth;
      handle.setPointerCapture(event.pointerId);
      document.body.classList.add('resizing-sidebar');
      const drag = e => { this.sidebarWidth = clampSidebar(startWidth + e.clientX - startX); };
      const stop = () => {
        handle.removeEventListener('pointermove', drag);
        handle.removeEventListener('pointerup', stop);
        handle.removeEventListener('pointercancel', stop);
        document.body.classList.remove('resizing-sidebar');
      };
      handle.addEventListener('pointermove', drag);
      handle.addEventListener('pointerup', stop);
      handle.addEventListener('pointercancel', stop);
    },
    nudgeSidebar(step) {
      this.sidebarWidth = clampSidebar(this.sidebarWidth + step);
    },
    resetSidebar() {
      this.sidebarWidth = SIDEBAR_DEFAULT;
    },
    setTheme(choice) {
      this.themeChoice = choice;
      theme.set(choice);
    },
    toggleStep(stepId) {
      this._toggle(this.expandedSteps, stepId);
    },
    toggleScenario(index) {
      this._toggle(this.expandedScenarios, index);
    },
    toggleTerm(id) {
      this._toggle(this.expandedTerms, id);
    },
    get anyScenariosExpanded() {
      for (const i of this._visible()) if (this.expandedScenarios[i]) return true;
      return false;
    },
    toggleAllScenarios() {
      const expand = !this.anyScenariosExpanded;
      for (const i of this._visible()) {
        if (expand) this.expandedScenarios[i] = true;
        else delete this.expandedScenarios[i];
      }
    },
    isVisible(index) {
      return this._visible().has(index);
    },
    // Scrolled once the body has opened: near the list's end a closed body
    // leaves too little below the card to bring it to the top, and the
    // browser stops the scroll short.
    scrollToAndExpand(id) {
      const index = data.scenarios.findIndex(s => s.id === id);
      if (index === -1) return;
      const wasOpen = !!this.expandedScenarios[index];
      this.expandedScenarios[index] = true;
      this.$nextTick(() => {
        const el = document.getElementById('scenario-' + index);
        if (!el) return;
        const scroll = () => el.scrollIntoView({ behavior: 'smooth', block: 'start' });
        const body = document.getElementById('scenario-body-' + index);
        if (wasOpen || !body || parseFloat(getComputedStyle(body).transitionDuration) === 0) {
          scroll();
          return;
        }
        const opened = (event) => {
          if (event.target !== body || event.propertyName !== 'grid-template-rows') return;
          body.removeEventListener('transitionend', opened);
          scroll();
        };
        body.addEventListener('transitionend', opened);
      });
    },
    goToScenario(nodeId) {
      this.mainView = 'scenarios';
      this.$nextTick(() => this.scrollToAndExpand(nodeId));
    },
    goToScenarioFresh(nodeId) {
      // Jumping in from a story sentence: clear whatever was filtering the
      // Scenarios view first, or the scenario you asked for can land behind a
      // filter that hides it. Kept out of goToScenario, which also serves
      // `#scenario=` deep links where the hash's own filters must win.
      this.resetFilters();
      this.goToScenario(nodeId);
    },
    resetFilters() {
      this.tagFilters = [];
      this.termFilters = [];
      this.suiteFilter = null;
      this.sentenceFilter = null;
      this.search = '';
      this.shownStatuses = allStatusesShown();
    },
    goToTerm(id) {
      // A stale `#term=` link would otherwise open an empty Glossary tab.
      if (!termRowsByKey.has(id)) return;
      this.mainView = 'glossary';
      if (expandableTermIds.has(id)) this.expandedTerms[id] = true;
      // Navigation, not refinement: Glossary filters that hide the term give
      // way. Read off the state, not the card, which a hidden tab hides too.
      if (this._termFiltered(id)) this._resetTermFilters();
      this.$nextTick(() => {
        // The Kind grouping of a sectioned glossary shows the cards' clones.
        const prefix = sectioned && this.glossaryGrouping === 'kind' ? 'kind-' : '';
        const el = document.getElementById(prefix + 'term-' + id);
        // x-show reveals an element in an animation frame, not on the tick,
        // so the scroll waits up to a few frames for the card to show.
        const scrollWhenShown = (frames) => {
          if (el.getClientRects().length) el.scrollIntoView({ behavior: 'smooth', block: 'start' });
          else if (frames) requestAnimationFrame(() => scrollWhenShown(frames - 1));
        };
        if (el) scrollWhenShown(3);
      });
    },
    _termFiltered(key) {
      const row = termRowsByKey.get(key);
      if (!this._termMatches(row)) return true;
      if (this.glossaryGrouping === 'section') return !this.sectionShown(row.section);
      return !this.glossaryKindFilter[row.kind];
    },
    _resetTermFilters() {
      this.glossarySearch = '';
      this.glossaryDefinitionFilter = 'all';
      this.glossaryKindFilter = { actor: true, object: true, activity: true, uncategorized: true };
      this.sectionFilters = [];
    },
    filterScenariosByTerm(id) {
      // Navigation, not refinement: the term arrives on its own rather than
      // intersected with whatever the Scenarios view was already filtered by.
      this.resetFilters();
      this.termFilters = [id];
      this.mainView = 'scenarios';
      // Reveal the active term rather than landing on an unrelated axis.
      if (hasGlossary) this.view = 'terms';
    },
    filterScenariosBySentence(key) {
      // Navigation, not refinement, as for a term.
      this.resetFilters();
      this.sentenceFilter = key;
      // Keep the timeline lit on the sentence you left from, so the Stories
      // tab is a way back rather than a fresh start.
      this.highlightedSentences = { [key.split(':')[1]]: true };
      this.mainView = 'scenarios';
    },
    clearSentenceFilter() {
      this.sentenceFilter = null;
    },
    sentenceLabel(key) {
      if (!key) return '';
      // A key from a stale link names no sentence here; its number still points.
      return lookup(sentenceLabels, key, `Sentence ${key.split(':')[1]}`);
    },
    removeTermFilter(id) {
      this.termFilters = this.termFilters.filter(t => t !== id);
    },
    removeTagFilter(tag) {
      this.tagFilters = this.tagFilters.filter(t => t !== tag);
    },
    clearSuiteFilter() {
      this.suiteFilter = null;
    },
    termLabel,
    tagLabel,
    isGroupActive(group) {
      return this._activeFilters().includes(group.id);
    },
    onGroupClick(group) {
      const selecting = !this.isGroupActive(group);
      // In the Terms view the group name is the filter control: unlike a tag,
      // a term has no pill on the scenario card to filter from, so the sidebar
      // owns that affordance. The chevron still expands (its own click stops
      // propagation before reaching here).
      if (this.view === 'terms') {
        this.termFilters = selecting
          ? [...this.termFilters, group.id]
          : this.termFilters.filter(t => t !== group.id);
      } else if (this.view === 'tags') {
        this.filterByTag(group.id);
      } else {
        this.suiteFilter = selecting ? group.id : null;
      }
      // Selecting a package or tag prefix opens it as well: the click that
      // narrows to one is nearly always the one that wants to see what is in
      // it, and hitting the chevron is the fussier target. Deselecting leaves
      // the tree open — collapsing under the cursor loses the reader's place.
      if (selecting && group.hasChildren) this.expandedGroups[group.id] = true;
    },
    filterByTag(tag) {
      // From Stories, a tag opens the Scenarios view filtered to it alone.
      if (this.mainView === 'stories') {
        this.resetFilters();
        this.mainView = 'scenarios';
      }
      if (this.tagFilters.includes(tag)) {
        this.tagFilters = this.tagFilters.filter(t => t !== tag);
      } else {
        // One active node per path, as in the suite tree: `ticket` AND
        // `ticket/CS-42` is just `ticket/CS-42`, so selecting an ancestor
        // widens to it and selecting a descendant narrows to it.
        const related = other => underPrefix(other, tag, TAG_SEP) || underPrefix(tag, other, TAG_SEP);
        this.tagFilters = [...this.tagFilters.filter(other => !related(other)), tag];
        this.view = 'tags';
      }
    },
    toggleAttachment(key) {
      if (this.expandedAttachments[key]) delete this.expandedAttachments[key];
      else this.expandedAttachments[key] = true;
    },
    openImage(button) {
      const { src, alt } = button.querySelector('img');
      this.imageView = { label: alt, width: 0, height: 0, shrunk: false, full: false };
      this.$refs.enlargedImage.src = src;
      this.$refs.imageViewer.showModal();
      this.$refs.imageStage.focus();
      this.measureImage();
    },
    closedImage() {
      this.imageView.full = false;
      this.$refs.enlargedImage.removeAttribute('src');
    },
    // Fitted, the image is as wide as it is shown; at full size there is
    // nothing to measure until it is fitted again.
    measureImage() {
      const image = this.$refs.enlargedImage;
      if (!this.$refs.imageViewer.open || this.imageView.full || !image.naturalWidth) return;
      this.imageView.width = image.naturalWidth;
      this.imageView.height = image.naturalHeight;
      this.imageView.shrunk = image.clientWidth < image.naturalWidth;
    },
    // A click zooms in as far as the image goes, and the next one closes it.
    // Back to the fit is the button's.
    clickedImage(event) {
      if (this.imageView.shrunk && !this.imageView.full) this.toggleImageSize(event);
      else this.$refs.imageViewer.close();
    },
    // A click on the image keeps the clicked point in the middle of the stage;
    // the button, which passes no event, keeps the image's own middle.
    toggleImageSize(event) {
      const view = this.imageView;
      const image = this.$refs.enlargedImage;
      const stage = this.$refs.imageStage;
      const x = event ? event.offsetX / image.clientWidth : 0.5;
      const y = event ? event.offsetY / image.clientHeight : 0.5;
      view.full = !view.full;
      this.$nextTick(() => {
        if (view.full) {
          stage.scrollTo(
            image.offsetLeft + x * image.clientWidth - stage.clientWidth / 2,
            image.offsetTop + y * image.clientHeight - stage.clientHeight / 2,
          );
        } else {
          this.measureImage();
        }
      });
    },
    // Copies the link without visiting it: writing it into the address bar
    // would overwrite the history entry holding the current filters.
    copyAnchor(btn) {
      this._copyAndFlash(window.location.href.split('#')[0] + '#' + btn.dataset.anchor, btn);
    },
    // Kept readable as `report_fragment` keeps a citation's: a nested tag's
    // `/` and a `:` survive URLSearchParams unescaped.
    tagAnchor(tag) {
      return 'tag=' + encodeURIComponent(tag).replace(/%2F|%3A/gi, decodeURIComponent);
    },
    hasCitation(kind, key) {
      return Object.hasOwn(window.__REPORT_DATA__.citations[kind], key);
    },
    // Python renders each form as a template holding the report's public URL —
    // the setting's, never `window.location` — that a target's row fills.
    copyCitation(kind, form, key, btn) {
      const citations = window.__REPORT_DATA__.citations;
      const row = lookup(citations[kind], key, null);
      if (row) this._copyAndFlash(fillCitation(citations.templates[form], row), btn);
    },
    // A second click on the button that opened the menu closes it. The first
    // entry takes focus, as a menu button's should, so the arrow keys work at
    // once whether the menu was opened by click or by keyboard.
    toggleCopyMenu(trigger) {
      const reopening = copyMenuTrigger !== trigger;
      this._closeCopyMenu(!reopening);
      if (!reopening) return;
      const { citationKind: kind, citationKey: key } = trigger.dataset;
      const cited = this.hasCitation(kind, key);
      copyMenu.querySelector('[data-copy-citations]').hidden = !cited;
      copyMenu.querySelector('[data-copy-entry="citation"]').hidden = !cited;
      copyMenu.querySelector('[data-copy-entry="narrated"]').hidden = !cited || kind !== 'scenario';
      copyMenu.querySelector('[data-copy-entry="defining"]').hidden = !cited || kind !== 'term' || !termsById.get(key)?.definition;
      copyMenu.hidden = false;
      copyMenuTrigger = trigger;
      trigger.setAttribute('aria-expanded', 'true');
      trigger.classList.add('copy-menu-open');
      this._placeCopyMenu(copyMenu, trigger);
      this._copyMenuItems(copyMenu)[0].focus({ preventScroll: true });
    },
    // Wired once, delegated like the tooltip. A press outside is caught in
    // the capture phase because most controls here stop their click from
    // bubbling; the menu is placed in viewport coordinates, so a scroll or
    // resize closes it rather than leaving it behind.
    _initCopyMenu() {
      const menu = document.getElementById('copy-menu');
      if (!menu) return;
      copyMenu = menu;
      menu.addEventListener('click', (event) => {
        const item = event.target.closest('[data-copy-entry]');
        if (item) this._copyMenuEntry(item.dataset.copyEntry);
      });
      menu.addEventListener('keydown', (event) => this._copyMenuKey(menu, event));
      // The pointer carries focus with it, so the arrow keys go on from the
      // entry it rests on and the menu never shows two entries lit.
      menu.addEventListener('pointermove', (event) => {
        const item = event.target.closest('[data-copy-entry]');
        if (item && item !== document.activeElement) item.focus();
      });
      document.addEventListener('pointerdown', (event) => {
        if (!copyMenuTrigger || menu.contains(event.target) || copyMenuTrigger.contains(event.target)) return;
        this._closeCopyMenu(false);
      }, true);
      const dismiss = () => this._closeCopyMenu(false);
      window.addEventListener('scroll', dismiss, { capture: true, passive: true });
      window.addEventListener('resize', dismiss);
    },
    _copyMenuEntry(entry) {
      const trigger = copyMenuTrigger;
      this._closeCopyMenu(true);
      const { citationKind: kind, citationKey: key } = trigger.dataset;
      if (entry === 'link') this.copyAnchor(trigger);
      else this.copyCitation(kind, entry, key, trigger);
    },
    // Tab closes the menu onto its button rather than moving on from the
    // menu's place at the end of the page.
    _copyMenuKey(menu, event) {
      const items = this._copyMenuItems(menu);
      const index = items.indexOf(document.activeElement);
      const moveTo = (next) => items[(next + items.length) % items.length].focus();
      switch (event.key) {
        case 'Escape':
        case 'Tab': this._closeCopyMenu(true); break;
        case 'ArrowDown': moveTo(index + 1); break;
        case 'ArrowUp': moveTo(index - 1); break;
        case 'Home': moveTo(0); break;
        case 'End': moveTo(items.length - 1); break;
        default: return;
      }
      event.preventDefault();
    },
    _copyMenuItems(menu) {
      return [...menu.querySelectorAll('[data-copy-entry]')].filter(item => !item.hidden);
    },
    // Below the button, flipped above where the viewport ends first, with the
    // first entry's icon right under the button's own.
    _placeCopyMenu(menu, trigger) {
      const button = trigger.getBoundingClientRect();
      const box = menu.getBoundingClientRect();
      const icon = menu.querySelector('[data-copy-entry] svg').getBoundingClientRect();
      const iconCenter = icon.left - box.left + icon.width / 2;
      placeBeside(menu, button, { left: button.left + button.width / 2 - iconCenter, gap: 2, below: true });
    },
    _closeCopyMenu(refocus) {
      if (!copyMenuTrigger) return;
      const trigger = copyMenuTrigger;
      copyMenuTrigger = null;
      copyMenu.hidden = true;
      markCopyMenuClosed(trigger);
      if (refocus) trigger.focus({ preventScroll: true });
    },
    // Only flip to the "copied" state once the text is actually on the
    // clipboard, or the icon would claim a success that never happened.
    _copyAndFlash(text, btn) {
      this._copyText(text).then((ok) => {
        if (!ok) return;
        btn.classList.add('anchor-copied');
        setTimeout(() => btn.classList.remove('anchor-copied'), 1200);
      });
    },
    _copyText(text) {
      // navigator.clipboard exists only in secure contexts (https, file://),
      // so a report served over plain http:// falls back to execCommand — as
      // does a writeText that rejects.
      if (navigator.clipboard && navigator.clipboard.writeText) {
        return navigator.clipboard.writeText(text).then(
          () => true,
          () => this._execCopy(text),
        );
      }
      return Promise.resolve(this._execCopy(text));
    },
    _execCopy(text) {
      try {
        const ta = document.createElement('textarea');
        ta.value = text;
        ta.style.position = 'fixed';
        ta.style.opacity = '0';
        document.body.appendChild(ta);
        ta.select();
        const ok = document.execCommand('copy');
        document.body.removeChild(ta);
        return ok;
      } catch (err) {
        return false;
      }
    },
    // Scoped to one card; the `document` fallback this replaces queried the
    // whole report.
    setHoverParam(name, el) {
      const scope = el?.closest('.scenario');
      if (!scope) return;
      this._clearParamHighlight(scope);
      if (!name) return;
      const safe = CSS.escape(name);
      scope.querySelectorAll(
        `th[data-param="${safe}"], td[data-param="${safe}"], span[data-param="${safe}"]`,
      ).forEach(e => e.classList.add('param-highlight'));
    },
    setHoverRow(rowEl) {
      const scope = rowEl?.closest('.scenario');
      if (!scope) return;
      const cells = new Map();
      // `data-subst` rather than `data-param`: the highlight keys on
      // `data-param`, which attachment cells and tree badges also carry, and
      // writing textContent into a badge would destroy its inline SVG.
      rowEl.querySelectorAll('td[data-subst]').forEach(td => {
        cells.set(td.dataset.subst, td);
      });
      this._previewSpans(rowEl, scope).forEach(span => {
        const cell = cells.get(span.dataset.subst);
        if (!cell) return;
        // Stash the original {token} once so re-entry stays idempotent.
        if (span.dataset.token === undefined) span.dataset.token = span.textContent;
        // `data-boolean` rather than the cell's text: a string 'true' prints
        // the same as the Boolean, but no phrase words it.
        const phrase = cell.dataset.boolean === 'True' ? span.dataset.truePhrase
          : cell.dataset.boolean === 'False' ? span.dataset.falsePhrase : undefined;
        span.textContent = phrase ?? cell.textContent.trim();
        span.classList.add('param-substituted');
      });
    },
    // The narration a hovered row previews into; the delta page keeps each
    // side's table to its own side's text.
    _previewSpans(rowEl, scope) {
      return [...scope.querySelectorAll('span[data-subst]')];
    },
    clearHoverRow(rowEl) {
      const scope = rowEl?.closest('.scenario');
      if (!scope) return;
      this._restoreTokens(scope);
    },
    // The undo of each hover effect, by scope rather than by the hovered
    // element: a clone being prepared is not in the page yet.
    _clearParamHighlight(scope) {
      scope.querySelectorAll('.param-highlight').forEach(e => e.classList.remove('param-highlight'));
    },
    _restoreTokens(scope) {
      scope.querySelectorAll('span.param-substituted').forEach(span => {
        if (span.dataset.token !== undefined) {
          span.textContent = span.dataset.token;
          delete span.dataset.token;
        }
        span.classList.remove('param-substituted');
      });
    },
    _clearPhaseOutline(scope) {
      scope.querySelectorAll('.phase-hover').forEach(e => e.classList.remove('phase-hover'));
      scope.querySelectorAll('.phase-outline').forEach(e => e.remove());
    },
    init() {
      showLocalTimes(document);
      this._readHash();
      // Search typing replaces the current entry (no per-keystroke history
      // spam); discrete navigations and filters push a back-able one. All
      // writes are suppressed while state is being applied FROM the hash.
      this.$watch('search', () => { if (!this._suppressHashWrite) this._writeHash('replace'); });
      ['tagFilters', 'termFilters', 'suiteFilter', 'sentenceFilter', 'shownStatuses', 'sectionFilters'].forEach(key => {
        this.$watch(key, () => { if (!this._suppressHashWrite) this._writeHash('push'); });
      });
      ['mainView', 'selectedStory'].forEach(key => {
        this.$watch(key, () => {
          if (!this._suppressHashWrite) this._writeHash('push');
          this.fillStoryCards();
        });
      });
      // Once Alpine has walked the page, so the cards cloned are initialized
      // ones and a `#view=stories` link lands with its story filled.
      this.$nextTick(() => this.fillStoryCards());
      this.$watch('glossaryGrouping', () => this.fillKindCards());
      // hashchange: manual URL edits / pasted links. popstate: back/forward.
      window.addEventListener('hashchange', () => this._readHash());
      window.addEventListener('popstate', () => this._readHash());
      // Capture phase + stopPropagation so a term pill inside a clickable
      // container navigates without also triggering that container's click.
      // Only a term ref navigates: other elements carry a term id for Alpine.
      document.addEventListener('click', (event) => {
        const pill = event.target.closest('.term-ref--link[data-term-id]');
        if (!pill) return;
        event.stopPropagation();
        // A ref names its card apart where it is not the tooltip's term.
        this.goToTerm(pill.dataset.termEntry || pill.dataset.termId);
      }, true);
      document.addEventListener('click', (event) => {
        const chip = event.target.closest('[data-sentence-id]');
        if (!chip) return;
        // The row's own jump control has a different destination; selecting
        // the row as well would fight it.
        if (event.target.closest('[data-sentence-jump]')) return;
        this.toggleSentenceHighlight(chip.dataset.sentenceId);
      });
      // The jump control filters the Scenarios view down to that sentence.
      document.addEventListener('click', (event) => {
        const jump = event.target.closest('[data-sentence-jump]');
        if (!jump) return;
        this.filterScenariosBySentence(jump.dataset.sentenceJump);
      });
      // A Stories-view card's jump opens the scenario in the Scenarios view.
      document.addEventListener('click', (event) => {
        const link = event.target.closest('[data-goto-scenario]');
        if (!link) return;
        event.preventDefault();
        this.goToScenarioFresh(link.dataset.gotoScenario);
      });
      this._initTermTooltip();
      this._initCopyMenu();
      this._initParamHover();
      this._initPhaseHover();
    },
    // Parameter-table hover, delegated. A per-cell `@mouseenter` pair was
    // ~60% of every Alpine directive on a large report, and seconds of its
    // startup. `pointerover`, not `mouseenter`, because only it bubbles.
    _initParamHover() {
      let cell = null;
      let row = null;
      const leaveCell = () => { if (cell) { this.setHoverParam(null, cell); cell = null; } };
      const leaveRow = () => { if (row) { this.clearHoverRow(row); row = null; } };
      document.addEventListener('pointerover', (event) => {
        const nextRow = event.target.closest('tr[data-case-row]');
        if (nextRow !== row) {
          leaveRow();
          row = nextRow;
          if (row) this.setHoverRow(row);
        }
        const nextCell = event.target.closest('[data-param]');
        if (nextCell !== cell) {
          leaveCell();
          cell = nextCell;
          if (cell) this.setHoverParam(cell.dataset.param, cell);
        }
      });
      // A pointer leaving the window fires no further `pointerover`.
      document.addEventListener('pointerout', (event) => {
        if (event.relatedTarget) return;
        leaveRow();
        leaveCell();
      });
    },
    // Phase hover, delegated the same way: a phase block in the narration and
    // the table columns it narrates carry one `data-block`, and pointing at
    // either outlines both. The id and status columns share a block of their
    // own. The boxes are measured, so they are redrawn whenever the table
    // resizes under a still pointer — a payload opened from its own badge,
    // mid-hover.
    _initPhaseHover() {
      let hovered = null;
      const redraw = new ResizeObserver(() => {
        if (!hovered) return;
        this._clearPhaseOutline(hovered.scope);
        this._outlinePhase(hovered.scope, hovered.block);
      });
      const leave = () => {
        if (!hovered) return;
        redraw.disconnect();
        this._clearPhaseOutline(hovered.scope);
        hovered = null;
      };
      document.addEventListener('pointerover', (event) => {
        const el = event.target.closest('[data-block]');
        const scope = el?.closest('.scenario');
        if (hovered && scope === hovered.scope && el.dataset.block === hovered.block) return;
        leave();
        if (!scope) return;
        hovered = { scope, block: el.dataset.block };
        this._outlinePhase(scope, el.dataset.block);
        scope.querySelectorAll('.param-table').forEach(table => redraw.observe(table));
      });
      document.addEventListener('pointerout', (event) => {
        if (!event.relatedTarget) leave();
      });
    },
    // Every table of the card: the delta page shows a scenario's two.
    _outlinePhase(scope, block) {
      const safe = CSS.escape(block);
      scope.querySelectorAll(`.phase-block[data-block="${safe}"]`).forEach(e => e.classList.add('phase-hover'));
      scope.querySelectorAll('.param-table').forEach(table => this._outlineColumns(table, safe));
    },
    // One box per run of adjacent columns and run of rows: the id and status
    // columns sit at opposite ends of a row. A visible row without the block's
    // cells (an error, an open payload) ends a run of rows rather than being
    // drawn through. A collapsed payload row has no height and does not.
    _outlineColumns(table, safe) {
      const wrap = table.parentElement;
      const origin = wrap.getBoundingClientRect();
      const columns = [];
      for (const cell of table.tHead.rows[0].querySelectorAll(`[data-block="${safe}"]`)) {
        const { left, right } = cell.getBoundingClientRect();
        const columnRun = columns[columns.length - 1];
        if (columnRun && cell.previousElementSibling === columnRun.cell) Object.assign(columnRun, { cell, right });
        else columns.push({ cell, left, right });
      }
      const rows = [];
      let rowRun = null;
      for (const row of table.rows) {
        const cell = row.querySelector(`[data-block="${safe}"]`);
        if (!cell) {
          if (row.getBoundingClientRect().height > 1) rowRun = null;
          continue;
        }
        const { top, bottom } = cell.getBoundingClientRect();
        if (!rowRun) rows.push(rowRun = { top });
        rowRun.bottom = bottom;
      }
      const boxes = rows.flatMap(({ top, bottom }) => columns.map(({ left, right }) => ({ left, right, top, bottom })));
      for (const { left, right, top, bottom } of boxes) {
        const outline = document.createElement('div');
        outline.className = 'phase-outline';
        outline.style.left = `${left - origin.left + wrap.scrollLeft}px`;
        outline.style.top = `${top - origin.top}px`;
        outline.style.width = `${right - left}px`;
        outline.style.height = `${bottom - top}px`;
        wrap.appendChild(outline);
      }
    },
    // One shared tooltip for every term ref, positioned `fixed` from the
    // ref's bounding box rather than done in CSS: term refs live inside
    // `overflow: hidden` collapsible bodies, which would clip an absolutely
    // positioned child.
    _initTermTooltip() {
      const tip = document.getElementById('term-tip');
      if (!tip) return;
      const nameEl = tip.querySelector('.term-tip-name');
      const changeEl = tip.querySelector('.term-tip-change');
      const defEl = tip.querySelector('.term-tip-def');
      const hide = () => { if (!tip.hidden) tip.hidden = true; };
      document.addEventListener('pointerover', (event) => {
        const pill = event.target.closest('.has-term-tip[data-term-id]');
        if (!pill) { return; }
        const term = termsById.get(pill.dataset.termId);
        if (!term) { return; }
        nameEl.textContent = term.canonical;
        // On the delta page a ref that opens a card names its term's change.
        const change = pill.dataset.change;
        changeEl.textContent = change ? `(${change})` : '';
        changeEl.hidden = !change;
        const def = term.definition_html || '';
        // innerHTML because a definition carries inline markup. Safe not
        // because the source is trusted, but because `definition_html`
        // escapes the text first and only re-admits <br>/<code>/<strong>/<em>,
        // none of which take attributes. Keep that invariant.
        defEl.innerHTML = def;
        defEl.hidden = !def;
        tip.hidden = false;
        const pillRect = pill.getBoundingClientRect();
        placeBeside(tip, pillRect, { left: pillRect.left, gap: 6, below: false });
      });
      document.addEventListener('pointerout', (event) => {
        const pill = event.target.closest('.has-term-tip[data-term-id]');
        if (!pill) return;
        if (event.relatedTarget && pill.contains(event.relatedTarget)) return;
        hide();
      });
      // Tooltip is positioned in viewport coords; any scroll invalidates it.
      window.addEventListener('scroll', hide, { capture: true, passive: true });
    },
    _readHash() {
      // Applying state from the hash must not itself write the hash (which
      // would create bogus history entries on back/forward).
      this._suppressHashWrite = true;
      const params = parseHash();
      // A link outlives the report it was copied from. A value this report no
      // longer has is dropped and named in the snackbar, rather than left to
      // filter the list down to nothing or fall back without a word.
      const stale = [];
      const keep = (kind, values, known) => values.filter((value) => {
        if (known(value)) return true;
        stale.push({ kind, value });
        return false;
      });
      const first = key => (params.has(key) ? [params.get(key)] : []);
      // One parameter per selected key, not a joined list: a tag is free text
      // and may itself hold any separator.
      this.tagFilters = keep('tag', params.getAll('tag').filter(Boolean), tag => knownTags.has(tag));
      this.suiteFilter = keep('suite', first('suite'), m => knownSuites.has(m))[0] ?? null;
      this.termFilters = keep('glossary term', params.getAll('term-filter').filter(Boolean),
        id => id === NO_TERMS || Object.hasOwn(termNames, id));
      this.sentenceFilter = keep('story sentence', first('sentence-filter'),
        key => Object.hasOwn(sentenceLabels, key))[0] ?? null;
      // A selection shows only in the Section grouping, so a link carrying one
      // switches to it. Without one, the grouping stays as it is.
      this.sectionFilters = keep('glossary section', params.getAll('section').filter(Boolean),
        key => knownSections.has(key));
      if (this.sectionFilters.length) this.glossaryGrouping = 'section';
      this._readFacets(params, keep);
      keep('view', first('view'), v => v === deserializeView(params));
      keep('story', first('story'), s => storyIds.includes(s));
      if (params.has('q')) this.search = params.get('q');
      else this.search = '';
      this.mainView = deserializeView(params);
      this.selectedStory = deserializeStory(params);
      // Derived, so a pasted `#sentence-filter=` link lands the way the in-app
      // jump does — lit on the sentence it names — and back/forward never
      // keeps a highlight from the state it left.
      this.highlightedSentences = this.sentenceFilter
        ? { [this.sentenceFilter.split(':')[1]]: true }
        : {};
      // The axis is ephemeral, but a link arriving with a filter should reveal
      // it. Only ever set, never reset — stepping back to an unfiltered state
      // must not yank the sidebar out from under the reader.
      if (this.termFilters.length && hasGlossary) this.view = 'terms';
      else if (this.tagFilters.length) this.view = 'tags';
      else if (this.suiteFilter) this.view = 'suites';
      const target = this._scenarioTarget(params);
      if (target && !target.id) stale.push({ kind: 'scenario', value: target.value });
      const targetTerm = params.get('term');
      const termKnown = targetTerm && keep('glossary term', [targetTerm], id => termRowsByKey.has(id)).length;
      if (termKnown) {
        this.goToTerm(targetTerm);
      } else if (target?.id) {
        this.goToScenario(target.id);
      }
      this._showStaleLink(stale);
      this.$nextTick(() => {
        this._suppressHashWrite = false;
        // Drop one-shot target params (scenario=/term=) and stale values
        // without adding history.
        if (target || targetTerm || stale.length) this._writeHash('replace');
      });
    },
    // The scenario a link opens: its value, and the scenario's id, or null
    // when this report has none by that name.
    _scenarioTarget(params) {
      const value = params.get('scenario');
      return value ? { value, id: scenarioFromParam(value) } : null;
    },
    _readFacets(params, keep) {
      this.shownStatuses = statusFacet.fromHash(params, 'status', keep);
    },
    // Re-created rather than updated, so a second stale link restarts the
    // countdown, which is the snackbar's own CSS animation.
    _showStaleLink(stale) {
      if (!stale.length) return;
      this.staleLink = null;
      this.$nextTick(() => { this.staleLink = stale; });
    },
    _writeHash(mode = 'push') {
      serializeHash(this._hashParams(), mode);
    },
    _hashParams() {
      const params = new URLSearchParams();
      if (this.mainView !== reportViews()[0]) params.set('view', this.mainView);
      if (this.mainView === 'stories' && this.selectedStory) params.set('story', this.selectedStory);
      for (const tag of this.tagFilters) params.append('tag', tag);
      if (this.suiteFilter) params.set('suite', this.suiteFilter);
      for (const termId of this.termFilters) params.append('term-filter', termId);
      if (this.sentenceFilter) params.set('sentence-filter', this.sentenceFilter);
      for (const key of this.sectionFilters) params.append('section', key);

      statusFacet.writeHash(params, 'status', this.shownStatuses);

      if (this.search) params.set('q', this.search);
      return params;
    },
  };
}
