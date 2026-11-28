"""Generate the Home page's feature animation from a timeline.

Run through `uv run nox -s animation`, which also derives the README copies.
Every animation shares one loop, and each element's keyframes are written from
the (start, end) windows below, so a beat moves by editing its constant. Text
is laid out from the fonts' real advance widths, which is why this needs
fontTools: an underline or highlight has to know where a word ends.
"""

import json
import sys
from html import escape
from pathlib import Path

from fontTools.ttLib import TTFont
from fontTools.varLib import instancer

HERE = Path(__file__).parent
FONTS = HERE.parent.parent / 'src' / 'pytest_given' / 'report' / 'templates' / 'fonts'
SANS_FONT = FONTS / 'source-sans-3-latin-wght-normal.woff2'

LOOP = 36.2  # timeline seconds; the page plays them SLOW times slower
SLOW = 1.6
STRETCH = 1.35  # the lint, citations and delta beats, slower still
WIDTH, HEIGHT = 1120, 620
PREFIX = 'pg-anim-'

type Frames = list[tuple[float, str]]
type Windows = list[tuple[float, float]]
type Tokens = list[tuple[str, str]]  # (text, highlight class)


def _sans_advances() -> dict[int, dict[str, int]]:
    advances = {}
    for weight in (400, 500, 600, 700):
        font = instancer.instantiateVariableFont(TTFont(SANS_FONT), {'wght': weight})
        cmap, metrics = font.getBestCmap(), font['hmtx']
        advances[weight] = {
            chr(code): metrics[glyph][0] for code, glyph in cmap.items()
        }
    return advances


SANS_ADVANCES = _sans_advances()


def sans_width(text: str, size: float, weight: int = 400) -> float:
    advances = SANS_ADVANCES[weight]
    return sum(advances.get(char, advances['n']) for char in text) * size / 1000


# ---------------------------------------------------------------- keyframes

still_rules: list[str] = []
keyframe_rules: list[str] = []
animation_rules: list[str] = []


def warp(seconds: float) -> float:
    """Timeline seconds to played seconds, before SLOW: from the lint beat on,
    the timeline plays STRETCH times slower."""
    if seconds <= T_LINT:
        return seconds
    return T_LINT + (seconds - T_LINT) * STRETCH


def percent(seconds: float) -> str:
    value = max(0.0, min(100.0, warp(seconds) / warp(LOOP) * 100))
    return f'{value:.3f}'.rstrip('0').rstrip('.') + '%'


def track(
    frames: Frames, still: str, timing: str = 'ease-in-out', extra: str = ''
) -> str:
    """A class animated through `frames` (seconds, declarations). `still` is its
    style when nothing animates: under reduced motion, the Report beat."""
    name = f'{PREFIX}a{len(keyframe_rules) + 1}'
    frames = sorted(frames, key=lambda frame: frame[0])
    if frames[0][0] > 0:
        frames.insert(0, (0.0, frames[0][1]))
    if frames[-1][0] < LOOP:
        frames.append((LOOP, frames[-1][1]))
    body = ' '.join(f'{percent(seconds)}{{{decl}}}' for seconds, decl in frames)
    keyframe_rules.append(f'@keyframes {name}{{{body}}}')
    still_rules.append(f'.{name}{{{still}{extra}}}')
    animation_rules.append(f'.{name}{{animation:{name} {PLAYED:g}s {timing} infinite}}')
    return name


def show(windows: Windows, still: bool, fade: float = 0.3, rise: float = 0) -> str:
    """Visible in each (start, end) window: fades in from start, out from end."""
    hidden = 'opacity:0' + (f';transform:translateY({rise}px)' if rise else '')
    shown = 'opacity:1' + (';transform:translateY(0)' if rise else '')
    frames: Frames = []
    for start, end in windows:
        if start <= 0:
            frames.append((0.0, shown))
        else:
            frames += [(start, hidden), (start + fade, shown)]
        frames += [(end, shown), (min(end + fade, LOOP), hidden)]
    if frames[0][0] > 0:
        frames.insert(0, (0.0, hidden))
    return track(frames, 'opacity:1' if still else 'opacity:0')


def slide(start: float, duration: float, distance: float, steps: int) -> str:
    """A horizontal shift by `distance`, in `steps`, kept until the loop ends."""
    before, after = 'transform:translateX(0)', f'transform:translateX({distance:.1f}px)'
    return track(
        [
            (start, before),
            (start + duration, after),
            (LOOP - 0.05, after),
            (LOOP, before),
        ],
        after,
        timing=f'steps({steps},end)',
    )


# ---------------------------------------------------------------- timeline

T_REPORT, T_GLOSSARY, T_LINT, T_CITE, T_DELTA, T_END = 6.6, 10.6, 14.2, 19.4, 26.8, 35.6
BEATS = [
    ('Agent', 0.0, T_REPORT),
    ('Report', T_REPORT, T_GLOSSARY),
    ('Glossary', T_GLOSSARY, T_LINT),
    ('Lint', T_LINT, T_CITE),
    ('Citations', T_CITE, T_DELTA),
    ('Delta', T_DELTA, LOOP),
]
T_FIX = T_LINT + 2.5  # the agent turns the bare expression into an assert
# The citations beat: the test passes, but the spec still shows it failed. The
# check finds the stale glyph, and the update flips it to passed.
C_CHECK, C_FLIP = (T_CITE + offset for offset in (1.4, 3.6))
# The delta beat: the agent edits the step text, then the check, then runs the delta.
D_STEP, D_CHECK, D_RUN = (T_DELTA + offset for offset in (1.0, 1.9, 2.8))
D_SHOW = D_RUN + 0.5  # the delta report's entries appear from here, one by one
PLAYED = round(warp(LOOP) * SLOW, 2)  # the loop as the page plays it, in seconds
# The docs page of each beat, relative to the Home page that inlines the SVG.
DOCS = {
    'Agent': 'ai-agents/',
    'Report': 'html-report/',
    'Glossary': 'guide/glossary/',
    'Lint': 'configuration/narration-lint/',
    'Citations': 'guide/citations/',
    'Delta': 'delta-report/',
}
CAPTIONS = {
    'Agent': 'Agents write narrated tests',
    'Report': 'Test runs create an interactive report',
    'Glossary': 'The glossary is linked with narrated tests',
    'Lint': 'Lint detects simple mistakes',
    'Citations': 'Citations link documents to relevant tests',
    'Delta': 'Review what changed between versions',
}

# ---------------------------------------------------------------- markup helpers

elements: list[str] = []


def add(markup: str) -> None:
    elements.append(markup)


def esc(text: str) -> str:
    return escape(text, quote=False)


def text(x: float, y: float, content: str, classes: str, extra: str = '') -> str:
    return f'<text x="{x:.1f}" y="{y:.1f}" class="{classes}"{extra}>{content}</text>'


def sans(
    x: float, y: float, content: str, size: float, weight: int = 400, color: str = 'ink'
) -> str:
    return (
        f'<text x="{x:.1f}" y="{y:.1f}" class="{PREFIX}sans {PREFIX}{color}" '
        f'font-size="{size}" font-weight="{weight}">{content}</text>'
    )


def title_bar(x: float, y: float, width: float, color: str) -> None:
    add(
        f'<path class="{PREFIX}{color}" d="M{x},{y + 34} V{y + 10} a10,10 0 0 1 10,-10 '
        f'H{x + width - 10} a10,10 0 0 1 10,10 V{y + 34} Z"/>'
    )
    for index in range(3):
        add(
            f'<circle class="{PREFIX}dot" cx="{x + 20 + index * 15}" cy="{y + 17}" r="4.5"/>'
        )


def frame(x: float, y: float, width: float, height: float, kind: str) -> str:
    return (
        f'<rect class="{PREFIX}{kind}-frame" x="{x + 0.5}" y="{y + 0.5}" '
        f'width="{width - 1}" height="{height - 1}" rx="9.5"/>'
    )


def window(x: float, y: float, width: float, height: float, kind: str) -> None:
    # The colour is drawn again over its shadow: a filter may shift what it
    # renders, and the typing covers have to match the window exactly.
    shape = f'x="{x}" y="{y}" width="{width}" height="{height}" rx="10"'
    add(f'<rect class="{PREFIX}{kind}-bg" {shape} filter="url(#{PREFIX}shadow)"/>')
    add(f'<rect class="{PREFIX}{kind}-bg" {shape}/>')
    title_bar(x, y, width, f'{kind}-bar')


# ---------------------------------------------------------------- frame

LX, LY, LW, LH = 20, 124, 590, 476  # the agent's window, left
RX, RY, RW, RH = 640, 124, 460, 476  # the output window, right
DOC_H = 230  # the citations beat's document window; a terminal's takes the rest
add(
    f'<rect class="{PREFIX}stage" x="0" y="0" width="{WIDTH}" height="{HEIGHT}" rx="18"/>'
)
window(LX, LY, LW, LH, 'ed')
# The output window steps aside while the citations beat shows two of its own.
OUTPUT_WINDOW = track(
    [
        (0.0, 'opacity:1'),
        (T_CITE, 'opacity:1'),
        (T_CITE + 0.35, 'opacity:0'),
        (T_DELTA - 0.35, 'opacity:0'),
        (T_DELTA, 'opacity:1'),
    ],
    'opacity:1',
)
add(f'<g class="{OUTPUT_WINDOW}">')
window(RX, RY, RW, RH, 'rp')
add('</g>')
add(
    text(
        LX + 72,
        LY + 22,
        'agent — hotel-booking',
        f'{PREFIX}bar-title {PREFIX}bar-title-ed',
    )
)

# ---------------------------------------------------------------- editor

CODE_SIZE = 16
CHAR = 0.6 * CODE_SIZE  # Source Code Pro advances 600/1000 em
CODE_X = LX + 50
LINE_PITCH = 31
TAB_Y = LY + 34
FIRST_LINE = LY + 100
TAB_LABEL = 'test_hotel_booking.py'

add(f'<path class="{PREFIX}ed-rule" d="M{LX},{TAB_Y + 32.5} h{LW}"/>')
add(text(LX + 18, TAB_Y + 21, TAB_LABEL, f'{PREFIX}mono {PREFIX}tab-title'))
add(
    f'<path class="{PREFIX}tab-line" d="M{LX + 14},{TAB_Y + 31} '
    f'h{len(TAB_LABEL) * 0.6 * 13 + 8:.1f}"/>'
)


def line_y(index: int) -> float:
    return FIRST_LINE + index * LINE_PITCH


def line_band(classes: str, index: int) -> None:
    add(
        f'<rect class="{classes}" x="{LX + 1}" y="{line_y(index) - CODE_SIZE - 3}" '
        f'width="{LW - 2}" height="{LINE_PITCH - 1}"/>'
    )


def code_spans(tokens: Tokens) -> str:
    return ''.join(
        f'<tspan class="{PREFIX}c-{kind}">{esc(chunk)}</tspan>' if kind else esc(chunk)
        for chunk, kind in tokens
    )


def code_length(tokens: Tokens) -> int:
    return sum(len(chunk) for chunk, _ in tokens)


def typed(
    x: float,
    y: float,
    tokens: Tokens,
    start: float,
    chars_per_second: float,
    still: bool = True,
) -> float:
    """Code that types itself in from `start`; returns when the typing ends."""
    count = code_length(tokens)
    duration = max(0.15, count / chars_per_second)
    span = count * CHAR + 3
    visible = show([(start - 0.02, T_END)], still, fade=0.02)
    reveal = 'opacity:1;transform:scaleX'
    cover = track(
        [
            (start, f'{reveal}(1)'),
            (start + duration, f'{reveal}(0)'),
            (LOOP - 0.05, f'{reveal}(0)'),
            (LOOP, f'{reveal}(1)'),
        ],
        'opacity:0',
        timing=f'steps({count},end)',
        extra=';transform-box:fill-box;transform-origin:100% 50%',
    )
    add(
        f'<g class="{visible}"><text x="{x:.1f}" y="{y}" class="{PREFIX}mono {PREFIX}code">'
        f'{code_spans(tokens)}</text><rect class="{cover} {PREFIX}cover" x="{x:.1f}" '
        f'y="{y - CODE_SIZE - 2}" width="{span:.1f}" height="{LINE_PITCH - 4}"/></g>'
    )
    caret = track(
        [
            (start, 'opacity:0;transform:translateX(0)'),
            (start + 0.01, 'opacity:1;transform:translateX(0)'),
            (start + duration, f'opacity:1;transform:translateX({span - 3:.1f}px)'),
            (
                start + duration + 0.25,
                f'opacity:0;transform:translateX({span - 3:.1f}px)',
            ),
        ],
        'opacity:0',
        timing=f'steps({count},end)',
    )
    add(
        f'<rect class="{caret} {PREFIX}caret" x="{x:.1f}" y="{y - CODE_SIZE + 1}" '
        f'width="2" height="{CODE_SIZE + 3}"/>'
    )
    return start + duration


LINES: list[Tokens] = [
    [
        ('@scenario', 'kw'),
        ('(', ''),
        ("'Cancelling a paid booking refunds it'", 'str'),
        (')', ''),
    ],
    [('def', 'kw'), (' ', ''), ('test_cancel_booking', 'fn'), ('():', '')],
    [
        ('    ', ''),
        ('with', 'kw'),
        (' given(', ''),
        ("t'a ", 'str'),
        ('{guest}', 'ref'),
        (' has a paid ', 'str'),
        ('{booking}', 'ref'),
        ("'", 'str'),
        ('):', ''),
    ],
    [('        stay = book(paid=', ''), ('True', 'kw'), (')', '')],
    [
        ('    ', ''),
        ('with', 'kw'),
        (' when(', ''),
        ("t'the ", 'str'),
        ('{guest}', 'ref'),
        (' cancels the ', 'str'),
        ('{booking}', 'ref'),
        ("'", 'str'),
        ('):', ''),
    ],
    [('        cancel(stay)', '')],
    [
        ('    ', ''),
        ('with', 'kw'),
        (' then(', ''),
        ("t'the ", 'str'),
        ('{payment}', 'ref'),
        (" is refunded'", 'str'),
        ('):', ''),
    ],
]
THEN_LINE = 6
CHECK_LINE = 7
INDENT = 8
CHECK: Tokens = [('stay.refunded', '')]  # reads the refund but asserts nothing
ASSERT: Tokens = [('assert ', 'kw')]
STEP_TEXT_END = code_length(LINES[THEN_LINE]) - 3  # before the closing `'):`
IN_FULL: Tokens = [(' in full', 'str'), ("'", 'str'), ('):', '')]
FULL_PRICE: Tokens = [(' == stay.price', '')]

for index in range(len(LINES) + 1):  # the check line is drawn on its own
    # Smaller than the code, so raised to its visual centre rather than its baseline.
    add(
        text(
            LX + 32,
            line_y(index) - 1.5,
            str(index + 1),
            f'{PREFIX}mono {PREFIX}lineno',
            ' text-anchor="end"',
        )
    )

typing_at = 2.0
for index, tokens in enumerate(LINES):
    typing_at = typed(CODE_X, line_y(index), tokens, typing_at, 72) + 0.06
check_x = CODE_X + INDENT * CHAR
# The assert is typed in front of the expression, which moves along with it;
# drawn after the assert's cover, so the cover never hides it.
assert_end = typed(check_x, line_y(CHECK_LINE), ASSERT, T_FIX, 24)
add(
    f'<g class="{slide(T_FIX, assert_end - T_FIX, len("assert ") * CHAR, len("assert "))}">'
)
typing_at = typed(check_x, line_y(CHECK_LINE), CHECK, typing_at, 72)
add('</g>')
assert typing_at < T_REPORT, typing_at

# The delta beat's edit: the closing `'):` gives way to ` in full'):`.
step_end_x = CODE_X + STEP_TEXT_END * CHAR
mask = show([(T_DELTA + 1.0, T_END)], False, fade=0.05)
add(
    f'<rect class="{mask} {PREFIX}cover" x="{step_end_x:.1f}" y="{line_y(THEN_LINE) - CODE_SIZE - 2}" '
    f'width="{4 * CHAR:.1f}" height="{LINE_PITCH - 4}"/>'
)
typed(step_end_x, line_y(THEN_LINE), IN_FULL, D_STEP + 0.05, 18, still=False)
# ...and the check compares the refund with the price: `stay.refunded` loses its
# `ed`, and ` == stay.price` follows. The expression sits after the typed assert.
refund_end_x = check_x + (len('assert ') + len('stay.refund')) * CHAR
check_mask = show([(D_CHECK, T_END)], False, fade=0.05)
add(
    f'<rect class="{check_mask} {PREFIX}cover" x="{refund_end_x:.1f}" y="{line_y(CHECK_LINE) - CODE_SIZE - 2}" '
    f'width="{3 * CHAR:.1f}" height="{LINE_PITCH - 4}"/>'
)
typed(refund_end_x, line_y(CHECK_LINE), FULL_PRICE, D_CHECK + 0.05, 30, still=False)

# Line bands, drawn over the code as a translucent tint: under it, the covers
# of an edit would punch holes into them. Each step line lights up as its
# report step appears.
STEP_LIGHTS = [(2, T_REPORT + 1.2), (4, T_REPORT + 2.1), (6, T_REPORT + 3.0)]
for index, start in STEP_LIGHTS:
    line_band(f'{show([(start, start + 0.9)], False, fade=0.2)} {PREFIX}hl', index)
line_band(
    f'{show([(D_STEP - 0.2, D_STEP + 1.0)], False, fade=0.2)} {PREFIX}hl', THEN_LINE
)
line_band(
    f'{show([(D_CHECK - 0.2, D_CHECK + 1.0)], False, fade=0.2)} {PREFIX}hl', CHECK_LINE
)
line_band(
    f'{show([(T_FIX + 0.3, T_FIX + 1.4)], False, fade=0.2)} {PREFIX}hl-ok', CHECK_LINE
)

# The glossary beat: while the report's Booking shows its definition, the code's
# `{booking}` refs get a box. Tight at the sides: the braces' own margins
# keep it off the glyphs, and wider, it would cut into the next character.
# Vertically centred on the ink, 11.45 above the baseline to 3.58 below.
term_glow = show([(T_GLOSSARY + 1.0, T_LINT - 0.6)], False, fade=0.2)
for index, tokens in enumerate(LINES):
    for position, (chunk, _) in enumerate(tokens):
        if chunk != '{booking}':
            continue
        ref_x = CODE_X + code_length(tokens[:position]) * CHAR
        ref_width = len(chunk) * CHAR
        add(
            f'<rect class="{term_glow} {PREFIX}term-box" x="{ref_x - 0.5:.1f}" y="{line_y(index) - 17:.1f}" '
            f'width="{ref_width + 1:.1f}" height="26" rx="5"/>'
        )


# The lint's squiggle under the expression that checks nothing.
squiggle_start = check_x
waves = ''.join(' l3,3 l3,-3' for _ in range(int(len('stay.refunded') * CHAR / 6)))
squiggle = show([(T_LINT + 1.4, T_FIX)], False, fade=0.2)
add(
    f'<path class="{squiggle} {PREFIX}squiggle" d="M{squiggle_start:.1f},{line_y(CHECK_LINE) + 5}{waves}"/>'
)


# ---------------------------------------------------------------- agent pane

PANE_Y = LY + 344
STRIP_SIZE = 15
STRIP_LINES = [PANE_Y + 34, PANE_Y + 62, PANE_Y + 90]
add(f'<path class="{PREFIX}ed-rule" d="M{LX},{PANE_Y + 0.5} h{LW}"/>')


def agent_line(
    row: int,
    start: float,
    end: float,
    parts: Tokens,
    bullet: str = 'dot',
    still: bool = False,
) -> None:
    """One line of the agent's transcript; `bullet` is prompt, dot, ok or fail."""
    y = STRIP_LINES[row]
    visible = show([(start, end)], still, fade=0.25, rise=4)
    x = LX + 22
    marks = {
        'prompt': f'<path class="{PREFIX}prompt" d="M{x},{y - 10} l6,5 l-6,5"/>',
        'dot': f'<circle class="{PREFIX}bullet" cx="{x + 3}" cy="{y - 5}" r="3.6"/>',
        'ok': f'<circle class="{PREFIX}bullet-ok" cx="{x + 3}" cy="{y - 5}" r="3.6"/>',
        'fail': f'<path class="{PREFIX}cross" d="M{x},{y - 9} l7,8 M{x + 7},{y - 9} l-7,8"/>',
    }
    spans = ''.join(
        f'<tspan class="{PREFIX}{kind}">{esc(chunk)}</tspan>' for chunk, kind in parts
    )
    add(
        f'<g class="{visible}">{marks[bullet]}<text x="{x + 18}" y="{y}" '
        f'class="{PREFIX}mono {PREFIX}strip">{spans}</text></g>'
    )


agent_line(
    0,
    0.3,
    T_LINT - 0.3,
    [('Cancelling a paid booking should refund it', 's-prompt')],
    'prompt',
    still=True,
)
agent_line(
    1,
    1.0,
    T_REPORT - 0.3,
    [('Using skill ', 's-dim'), ('pytest-given-authoring', 's-accent')],
    still=True,
)
agent_line(2, 1.6, T_REPORT - 0.3, [('Writing test_hotel_booking.py', 's-dim')])
agent_line(
    1,
    T_REPORT,
    T_LINT - 0.3,
    [('Running ', 's-dim'), ('pytest --given-html', 's-code')],
)
agent_line(
    2,
    T_GLOSSARY - 0.8,
    T_LINT - 0.3,
    [('4 tests · report.html written', 's-dim')],
    'ok',
)
agent_line(
    0, T_LINT, T_CITE - 0.3, [('Running ', 's-dim'), ('pytest --given-lint', 's-code')]
)
agent_line(
    1,
    T_LINT + 1.6,
    T_CITE - 0.3,
    [('then-without-check', 's-err'), (': the refund is never asserted', 's-dim')],
    'fail',
)
agent_line(2, T_FIX - 0.4, T_CITE - 0.3, [('Making the check an assert', 's-dim')])
agent_line(
    0,
    T_CITE + 0.2,
    T_DELTA - 0.3,
    [('Sync the spec citations', 's-prompt')],
    'prompt',
)
agent_line(
    1,
    C_CHECK + 0.5,
    T_DELTA - 0.3,
    [
        ('The spec shows ', 's-dim'),
        ('failed', 's-err'),
        (', but the test ', 's-dim'),
        ('passed', 's-ok'),
    ],
    'fail',
)
agent_line(
    2,
    C_FLIP + 0.3,
    T_DELTA - 0.3,
    [('Updated the citation · spec shows ', 's-dim'), ('passed', 's-ok')],
    'ok',
)
agent_line(
    0,
    T_DELTA + 0.2,
    T_END,
    [('Refunds are always in full, say so', 's-prompt')],
    'prompt',
)
agent_line(1, D_STEP - 0.2, T_END, [('Editing test_cancel_booking', 's-dim')])
agent_line(
    2,
    D_RUN,
    T_END,
    [('Running ', 's-dim'), ('pytest-given delta v1.json v2.json', 's-code')],
)

# ---------------------------------------------------------------- connector

LINK_Y = LY + 200
# Each time the test produces something new on the right.
OUTPUT_MOMENTS = (T_REPORT + 0.1, T_LINT + 0.1, C_FLIP, D_RUN + 0.2)
arrow_frames: Frames = [(0.0, 'opacity:0;transform:translate(-5px,0)')]
for moment in OUTPUT_MOMENTS:
    # In the citations beat it points at the middle of the document's window,
    # moving there while hidden.
    rise = RY + DOC_H / 2 - LINK_Y if T_CITE < moment < T_DELTA else 0
    arrow_frames += [
        (moment, f'opacity:0;transform:translate(-5px,{rise:g}px)'),
        (moment + 0.3, f'opacity:1;transform:translate(0,{rise:g}px)'),
        (moment + 1.2, f'opacity:1;transform:translate(0,{rise:g}px)'),
        (moment + 1.6, f'opacity:0;transform:translate(3px,{rise:g}px)'),
    ]
arrow = track(arrow_frames, 'opacity:0')
# Within the gap between the windows: over either one, it would need a halo,
# and a halo in the stage colour shows on the light scheme's dark editor.
# Centred in the gap: the mitred tip reaches about 2.8 past its point.
arrow_path = f'M{LX + LW + 3},{LINK_Y} H{RX - 6} M{RX - 15},{LINK_Y - 9} l9,9 l-9,9'

# ---------------------------------------------------------------- output window

CONTENT_X = RX + 18
TOP = RY + 34


def scene(
    start: float, end: float, title: str, background: str, still: bool = False
) -> None:
    add(f'<g class="{show([(start, end)], still, fade=0.35)}">')
    # Rounded at the bottom like the window it covers.
    add(
        f'<path class="{PREFIX}{background}" d="M{RX},{TOP} H{RX + RW} V{RY + RH - 10} '
        f'a10,10 0 0 1 -10,10 H{RX + 10} a10,10 0 0 1 -10,-10 Z"/>'
    )
    if background == 'term-bg':
        title_bar(RX, RY, RW, 'term-bar')
    ink = 'ed' if background == 'term-bg' else 'rp'
    add(
        text(RX + 72, RY + 22, esc(title), f'{PREFIX}bar-title {PREFIX}bar-title-{ink}')
    )


def end_scene() -> None:
    add('</g>')


def card(x: float, y: float, height: float, status: str) -> str:
    return (
        f'<rect class="{PREFIX}card" x="{x}" y="{y}" width="{RW - 36}" height="{height}" rx="8"/>'
        f'<rect class="{PREFIX}fill-{status}" x="{x + 7}" y="{y + 8}" width="3.5" '
        f'height="{height - 16}" rx="1.75"/>'
    )


def chevron(x: float, y: float, open_: bool = True) -> str:
    shape = (
        f'M{x},{y - 6} l4.5,4.5 l4.5,-4.5'
        if open_
        else f'M{x + 2},{y - 10} l4.5,4.5 l-4.5,4.5'
    )
    return f'<path class="{PREFIX}stroke-muted" d="{shape}"/>'


def narration(x: float, y: float, parts: Tokens, size: float = 15.5) -> str:
    """A step's text: term refs underlined in their kind's colour, `ins` words
    on the delta's added-words band."""
    marks, spans = [], []
    cursor = x
    for chunk, kind in parts:
        advance = sans_width(chunk, size, 600 if kind == 'ins' else 400)
        if kind == 'ins':
            marks.append(
                f'<rect class="{PREFIX}ins-bg" x="{cursor - 1:.1f}" y="{y - size * 0.82:.1f}" '
                f'width="{advance + 2:.1f}" height="{size * 1.08:.1f}" rx="2"/>'
            )
            spans.append(
                f'<tspan class="{PREFIX}ins" font-weight="600">{esc(chunk)}</tspan>'
            )
        elif kind:
            marks.append(
                f'<path class="{PREFIX}ul-{kind}" d="M{cursor:.1f},{y + 4:.1f} h{advance:.1f}"/>'
            )
            spans.append(f'<tspan class="{PREFIX}ink">{esc(chunk)}</tspan>')
        else:
            spans.append(esc(chunk))
        cursor += advance
    return ''.join(marks) + (
        f'<text x="{x:.1f}" y="{y:.1f}" class="{PREFIX}sans {PREFIX}narr" '
        f'font-size="{size}">{"".join(spans)}</text>'
    )


STEPS = [
    (
        'Given',
        [('a ', ''), ('Guest', 'actor'), (' has a paid ', ''), ('Booking', 'object')],
    ),
    (
        'When',
        [
            ('the ', ''),
            ('Guest', 'actor'),
            (' cancels the ', ''),
            ('Booking', 'object'),
        ],
    ),
    ('Then', [('the ', ''), ('Payment', 'object'), (' is refunded', '')]),
]
KEYWORD_X = CONTENT_X + 38
STEP_X = KEYWORD_X + 50
SCENARIO = 'Cancelling a paid booking refunds it'

# --- The HTML report: the agent, report and glossary beats
REPORT_END = T_LINT - 0.35
scene(0.0, REPORT_END, 'report.html', 'rp-page', still=True)
add(sans(CONTENT_X, TOP + 36, 'Hotel Booking Example', 18, 700))
add(sans(CONTENT_X, TOP + 62, 'Scenarios', 13, 600, 'accent'))
add(
    f'<path class="{PREFIX}accent-line" d="M{CONTENT_X},{TOP + 70} h{sans_width("Scenarios", 13, 600):.1f}"/>'
)
add(sans(CONTENT_X + 78, TOP + 62, 'Stories', 13, 500, 'muted'))
add(sans(CONTENT_X + 136, TOP + 62, 'Glossary', 13, 500, 'muted'))
add(f'<path class="{PREFIX}rule" d="M{CONTENT_X},{TOP + 71} H{RX + RW - 18}"/>')

card_y, card_height = TOP + 88, 162
passed_x = RX + RW - 36 - sans_width('passed', 12.5, 600)
add(
    f'<g class="{show([(T_REPORT + 0.4, REPORT_END)], True, fade=0.35, rise=6)}">'
    + card(CONTENT_X, card_y, card_height, 'passed')
    + chevron(CONTENT_X + 20, card_y + 31)
    + sans(KEYWORD_X, card_y + 30, SCENARIO, 15.5, 700)
    + f'<path class="{PREFIX}stroke-passed" d="M{passed_x - 16},{card_y + 23} l3.5,4 l7,-9"/>'
    + sans(passed_x, card_y + 30, 'passed', 12.5, 600, 'passed')
    + '</g>'
)
step_ys = [card_y + 68, card_y + 101, card_y + 134]
for (keyword, parts), step_y, (_, lit_at) in zip(
    STEPS, step_ys, STEP_LIGHTS, strict=True
):
    visible = show([(lit_at, REPORT_END)], True, fade=0.3, rise=5)
    add(
        f'<g class="{visible}">{sans(KEYWORD_X, step_y, keyword, 15.5, 600)}{narration(STEP_X, step_y, parts)}</g>'
    )

ROWS = [
    ('A paid booking is confirmed to every guest', 'passed'),
    ('A declined payment leaves the booking pending', 'failed'),
    ('Rebooking restores a cancelled booking', 'xfailed'),
]
for position, (row_title, status) in enumerate(ROWS):
    row_y = card_y + card_height + 12 + position * 46
    visible = show(
        [(T_REPORT + 0.6 + position * 0.12, REPORT_END)], True, fade=0.35, rise=6
    )
    add(
        f'<g class="{visible}">{card(CONTENT_X, row_y, 38, status)}'
        f'{chevron(CONTENT_X + 18, row_y + 26, open_=False)}'
        f'{sans(KEYWORD_X, row_y + 24, esc(row_title), 14, 600)}</g>'
    )

# The glossary beat: a cursor hovers the Given step's Booking.
term_x = STEP_X + sans_width('a Guest has a paid ', 15.5)
term_width = sans_width('Booking', 15.5)
term_y = step_ys[0]
hover = show([(T_GLOSSARY + 1.0, T_LINT - 0.6)], False, fade=0.15)
add(
    f'<path class="{hover} {PREFIX}ul-object-hover" d="M{term_x:.1f},{term_y + 4:.1f} h{term_width:.1f}"/>'
)
tip_width = 286
tip_x, tip_y = min(term_x - 40, RX + RW - 14 - tip_width), term_y + 14
add(
    f'<g class="{show([(T_GLOSSARY + 1.15, T_LINT - 0.6)], False, fade=0.2, rise=-4)}">'
    f'<rect class="{PREFIX}tip" x="{tip_x:.1f}" y="{tip_y:.1f}" width="{tip_width}" height="70" '
    f'rx="6" filter="url(#{PREFIX}shadow)"/>'
    f'<path class="{PREFIX}tip" d="M{term_x + term_width / 2 - 6:.1f},{tip_y + 0.5:.1f} l6,-6 l6,6 z"/>'
    + sans(tip_x + 14, tip_y + 24, 'Booking', 14.5, 700, 'tip-ink')
    + f'<text x="{tip_x + 14:.1f}" y="{tip_y + 50:.1f}" class="{PREFIX}sans {PREFIX}tip-ink" '
    f'font-size="13.5">A claim on one or more <tspan font-weight="700">rooms</tspan> '
    f'for given dates.</text></g>'
)
rest = f'{RX + RW - 60:.0f}px,{RY + RH - 40:.0f}px'
on_term = f'{term_x + term_width * 0.55:.0f}px,{term_y - 4:.0f}px'
cursor = track(
    [
        (0.0, f'opacity:0;transform:translate({rest})'),
        (T_GLOSSARY + 0.1, f'opacity:0;transform:translate({rest})'),
        (T_GLOSSARY + 0.25, f'opacity:1;transform:translate({rest})'),
        (T_GLOSSARY + 1.0, f'opacity:1;transform:translate({on_term})'),
        (T_LINT - 0.6, f'opacity:1;transform:translate({on_term})'),
        (T_LINT - 0.3, f'opacity:0;transform:translate({on_term})'),
    ],
    'opacity:0',
)
add(
    f'<path class="{cursor} {PREFIX}cursor" d="M0,0 V17 l4.5,-4 l3,7 l3,-1.3 l-3,-6.7 h6 z"/>'
)
end_scene()

# --- A terminal: the lint beat
TERM_SIZE = 13.5
TERM_PITCH = 22


def term_line(
    x: float, top: float, row: int, start: float, end: float, parts: Tokens
) -> None:
    visible = show([(start, end)], False, fade=0.12)
    spans = ''.join(
        f'<tspan class="{PREFIX}t-{kind}">{esc(chunk)}</tspan>' for chunk, kind in parts
    )
    add(
        f'<text x="{x}" y="{top + row * TERM_PITCH}" class="{PREFIX}mono {PREFIX}term {visible}" '
        f'font-size="{TERM_SIZE}">{spans}</text>'
    )


scene(T_LINT, T_CITE - 0.35, 'terminal', 'term-bg')
lint_at = T_LINT + 0.4
progress: Tokens = [
    ('test_hotel_booking.py ', 'ink'),
    ('.', 'ok'),
    ('              [100%]', 'dim'),
]
lint_lines: list[tuple[int, float, Tokens]] = [
    (0, lint_at, [('$ ', 'dim'), ('pytest --given-lint', 'ink')]),
    (1, lint_at + 0.6, progress),
    (
        2,
        lint_at + 0.9,
        [('= pytest-given: narration lint (1 finding, 1 error) =', 'err')],
    ),
    (3, lint_at + 1.0, [('ERROR', 'err-b'), (' then-without-check', 'ink')]),
    (4, lint_at + 1.0, [('  test_hotel_booking.py::test_cancel_booking', 'ink')]),
    (5, lint_at + 1.0, [("  then 'the Payment is refunded'", 'ink')]),
    (6, lint_at + 1.0, [('  contains no assertion (test_hotel_booking.py:7)', 'dim')]),
    (8, T_FIX + 0.9, [('$ ', 'dim'), ('pytest --given-lint', 'ink')]),
    (9, T_FIX + 1.4, progress),
    (10, T_FIX + 1.6, [('= pytest-given: narration lint (no findings) =', 'ok')]),
    (11, T_FIX + 1.7, [('================ 1 passed in 0.03s ================', 'ok')]),
]
for row, start, parts in lint_lines:
    term_line(CONTENT_X, TOP + 34, row, start, T_CITE, parts)
end_scene()

# --- A design spec that cites the scenario: the citations beat
TERM_Y = RY + DOC_H + 16
TERM_H = RH - DOC_H - 16


def small_window(
    y: float, height: float, body: str, bar: str, kind: str, title: str
) -> None:
    shape = f'x="{RX}" y="{y}" width="{RW}" height="{height}" rx="10"'
    add(f'<rect class="{PREFIX}{body}" {shape} filter="url(#{PREFIX}shadow)"/>')
    add(f'<rect class="{PREFIX}{body}" {shape}/>')
    title_bar(RX, y, RW, bar)
    add(text(RX + 72, y + 22, title, f'{PREFIX}bar-title {PREFIX}bar-title-{kind}'))
    add(frame(RX, y, RW, height, kind))


add(f'<g class="{show([(T_CITE, T_DELTA - 0.35)], False, fade=0.35)}">')
small_window(RY, DOC_H, 'rp-surface', 'rp-bar', 'rp', 'docs/specs/refunds.md')
small_window(TERM_Y, TERM_H, 'term-bg', 'term-bar', 'ed', 'terminal')
MD_SIZE = 14
md_y = TOP + 40
add(
    f'<text x="{CONTENT_X}" y="{md_y}" class="{PREFIX}mono {PREFIX}md-h" font-size="{MD_SIZE + 1}" font-weight="700"># Refunds</text>'
)
add(
    f'<text x="{CONTENT_X}" y="{md_y + 36}" class="{PREFIX}mono {PREFIX}md" font-size="{MD_SIZE}">A guest who cancels a paid booking</text>'
)
add(
    f'<text x="{CONTENT_X}" y="{md_y + 58}" class="{PREFIX}mono {PREFIX}md" font-size="{MD_SIZE}">before arrival gets the payment back.</text>'
)
citation_y = md_y + 96


def glyph_passed(x: float, y: float) -> str:
    return (
        f'<rect class="{PREFIX}fill-glyph-ok" x="{x}" y="{y - 13}" width="16" height="16" rx="3.5"/>'
        f'<path class="{PREFIX}stroke-white" d="M{x + 3.6},{y - 5} l3,3.2 l5.6,-6.6"/>'
    )


def glyph_failed(x: float, y: float) -> str:
    return f'<path class="{PREFIX}stroke-glyph-fail" d="M{x + 2},{y - 11} l12,12 M{x + 14},{y - 11} l-12,12"/>'


flipped = C_FLIP + 0.3  # the spec's glyph turns from failed to passed
add(
    f'<g class="{show([(flipped, T_DELTA)], False, fade=0.15)}">{glyph_passed(CONTENT_X, citation_y)}</g>'
)
add(
    f'<g class="{show([(T_CITE, flipped)], False, fade=0.15)}">{glyph_failed(CONTENT_X, citation_y)}</g>'
)
flash = show([(flipped - 0.05, flipped + 0.7)], False, fade=0.2)
add(
    f'<rect class="{flash} {PREFIX}flash" x="{CONTENT_X - 6}" y="{citation_y - 19}" width="{RW - 24}" height="28" rx="4"/>'
)
link_x = CONTENT_X + 3 * 0.6 * MD_SIZE
add(
    f'<text x="{link_x:.1f}" y="{citation_y}" class="{PREFIX}mono {PREFIX}md" font-size="{MD_SIZE}">'
    f'<tspan class="{PREFIX}md-dim">[</tspan><tspan class="{PREFIX}md-link">{SCENARIO}</tspan>'
    f'<tspan class="{PREFIX}md-dim">](…)</tspan></text>'
)

box_x, box_top = CONTENT_X, TERM_Y + 34 + 28
# Each test run, then the update that writes its status into the spec.
citation_lines: list[tuple[int, float, Tokens]] = [
    (0, T_CITE + 0.4, [('$ ', 'dim'), ('pytest --given-json', 'ink')]),
    (1, T_CITE + 0.7, [('1 passed', 'ok')]),
    (2, C_CHECK, [('$ ', 'dim'), ('pytest-given citations check', 'ink')]),
    (3, C_CHECK + 0.4, [('docs/specs/refunds.md:6: stale glyph', 'ink')]),
    (5, C_FLIP - 0.3, [('$ ', 'dim'), ('pytest-given citations update', 'ink')]),
    (6, C_FLIP, [('citations: updated 1 document', 'ok')]),
]
for row, start, parts in citation_lines:
    term_line(box_x, box_top, row, start, T_DELTA, parts)
# The finding's detail line, `    ❌ → ✅`, drawn: the fonts carry no emoji.
detail_x, detail_y = box_x + 4 * 0.6 * TERM_SIZE, box_top + 4 * TERM_PITCH
add(
    f'<g class="{show([(C_CHECK + 0.4, T_DELTA)], False, fade=0.12)}">{glyph_failed(detail_x, detail_y)}'
    f'<path class="{PREFIX}stroke-dim" d="M{detail_x + 24},{detail_y - 5} h16 m-5,-4 l5,4 l-5,4"/>'
    f'{glyph_passed(detail_x + 48, detail_y)}</g>'
)
end_scene()

# --- The delta report
scene(T_DELTA, T_END, 'delta.html', 'rp-page')
delta_at = D_SHOW
add(sans(CONTENT_X, TOP + 36, 'Hotel Booking Example', 18, 700))
versions_x = RX + RW - 18 - 46 - sans_width('v2', 14, 700)  # v2 sits 46 after v1
add(sans(versions_x, TOP + 35, 'v1', 14, 700))
add(
    f'<path class="{PREFIX}stroke-muted" d="M{versions_x + 22},{TOP + 30} h16 m-5,-4 l5,4 l-5,4"/>'
)
add(sans(versions_x + 46, TOP + 35, 'v2', 14, 700))
add(sans(CONTENT_X, TOP + 66, '3 changes', 14.5, 700))
add(
    sans(
        CONTENT_X + sans_width('3 changes  ', 14.5, 700),
        TOP + 66,
        '1 added, 1 changed, 1 removed',
        13.5,
        400,
        'muted',
    )
)


def right_label(y: float, label: str, color: str) -> str:
    return sans(RX + RW - 36 - sans_width(label, 12.5, 700), y, label, 12.5, 700, color)


changed_y = TOP + 84
changed_steps = [
    ('Given', STEPS[0][1]),
    ('When', STEPS[1][1]),
    (
        'Then',
        [
            ('the ', ''),
            ('Payment', 'object'),
            (' is refunded ', ''),
            ('in full', 'ins'),
        ],
    ),
]
add(
    f'<g class="{show([(delta_at, T_END)], False, fade=0.3, rise=6)}">'
    + card(CONTENT_X, changed_y, 150, 'changed')
    + chevron(CONTENT_X + 20, changed_y + 31)
    + sans(KEYWORD_X, changed_y + 30, SCENARIO, 15.5, 700)
    + right_label(changed_y + 30, 'changed', 'changed')
    + ''.join(
        sans(KEYWORD_X, changed_y + 64 + row * 30, keyword, 14.5, 600)
        + narration(STEP_X, changed_y + 64 + row * 30, parts, size=14.5)
        for row, (keyword, parts) in enumerate(changed_steps)
    )
    + '</g>'
)
added_y = changed_y + 162
add(
    f'<g class="{show([(delta_at + 0.7, T_END)], False, fade=0.3, rise=6)}">'
    + card(CONTENT_X, added_y, 38, 'added')
    + chevron(CONTENT_X + 18, added_y + 26, open_=False)
    + sans(KEYWORD_X, added_y + 24, 'A late cancellation is refunded in full', 14, 600)
    + right_label(added_y + 24, 'added', 'added')
    + '</g>'
)
removed_y = added_y + 46
removed_title = 'A late cancellation keeps the payment'
add(
    f'<g class="{show([(delta_at + 1.4, T_END)], False, fade=0.3, rise=6)}">'
    + card(CONTENT_X, removed_y, 38, 'removed')
    + chevron(CONTENT_X + 18, removed_y + 26, open_=False)
    + sans(KEYWORD_X, removed_y + 24, removed_title, 14, 600, 'muted')
    + f'<path class="{PREFIX}strike" d="M{KEYWORD_X},{removed_y + 19.5} '
    f'h{sans_width(removed_title, 14, 600):.1f}"/>'
    + right_label(removed_y + 24, 'removed', 'removed')
    + '</g>'
)
term_row_y = removed_y + 46
pill_width = sans_width('+ Full refund', 13, 600) + 20
add(
    f'<g class="{show([(delta_at + 2.1, T_END)], False, fade=0.3, rise=6)}">'
    + card(CONTENT_X, term_row_y, 38, 'added')
    + sans(CONTENT_X + 20, term_row_y + 24, 'Glossary', 14, 600, 'muted')
    + f'<rect class="{PREFIX}chip-added" x="{CONTENT_X + 92}" y="{term_row_y + 9}" '
    f'width="{pill_width:.1f}" height="21" rx="10.5"/>'
    + sans(CONTENT_X + 102, term_row_y + 24, '+ Full refund', 13, 600, 'added')
    + right_label(term_row_y + 24, 'added', 'added')
    + '</g>'
)
end_scene()

# Outlines, over the scenes, for a window whose colour is close to the stage's:
# both in the dark scheme, the output window in the light one.
add(frame(LX, LY, LW, LH, 'ed'))
add(f'<g class="{OUTPUT_WINDOW}">{frame(RX, RY, RW, RH, "rp")}</g>')
# Drawn last, so its slide never passes under a window.
add(f'<path class="{arrow} {PREFIX}arrow" d="{arrow_path}"/>')

# ---------------------------------------------------------------- chips and captions

CHIP_Y = 20
chip_widths = [sans_width(name, 13.5, 600) + 26 for name, _, _ in BEATS]
chip_x = (WIDTH - (sum(chip_widths) + 10 * (len(BEATS) - 1))) / 2
for (name, start, end), chip_width in zip(BEATS, chip_widths, strict=True):
    middle = chip_x + chip_width / 2
    label = (
        f'<text x="{middle:.1f}" y="{CHIP_Y + 19}" class="{PREFIX}sans {{ink}}" '
        f'font-size="13.5" font-weight="600" text-anchor="middle">{name}</text>'
    )
    pill = f'<rect class="{{fill}}" x="{chip_x:.1f}" y="{CHIP_Y}" width="{chip_width:.1f}" height="28" rx="14"/>'
    active = show(
        [(start, end - 0.2 if end < LOOP else T_END)], name == 'Report', fade=0.2
    )
    add(
        f'<g class="{PREFIX}chip-btn" role="button" tabindex="0" aria-label="Show {name}" '
        f'data-start="{warp(start) * SLOW:g}" data-href="{DOCS[name]}">'
        + pill.format(fill=f'{PREFIX}chip')
        + label.format(ink=f'{PREFIX}chip-ink')
        + f'<g class="{active}">'
        + pill.format(fill=f'{PREFIX}chip-on')
        + label.format(ink=f'{PREFIX}chip-on-ink')
        + '</g></g>'
    )
    chip_x += chip_width + 10

for name, start, end in BEATS:
    caption = show(
        [(start + 0.1, end - 0.35 if end < LOOP else T_END)],
        name == 'Report',
        fade=0.3,
        rise=4,
    )
    add(
        f'<text x="{WIDTH / 2}" y="94" class="{caption} {PREFIX}sans {PREFIX}caption" '
        f'font-size="20" font-weight="600" text-anchor="middle">{esc(CAPTIONS[name])}</text>'
    )

# ---------------------------------------------------------------- style

COLOR_TOKENS = json.loads((HERE / 'tokens.json').read_text(encoding='utf-8'))
LIGHT = ''.join(
    f'      --pg-anim-{name}: {value};\n'
    for name, value in COLOR_TOKENS['light'].items()
)
DARK = ''.join(
    f'      --pg-anim-{name}: {value};\n'
    for name, value in COLOR_TOKENS['dark'].items()
    if COLOR_TOKENS['light'][name] != value
)
STYLE_RULES = {
    'sans': 'font-family: "Source Sans 3", system-ui, sans-serif',
    'mono': 'font-family: "Source Code Pro", ui-monospace, monospace',
    'stage': 'fill: var(--pg-anim-stage)',
    'ed-bg': 'fill: var(--pg-anim-ed-bg)',
    'ed-bar': 'fill: var(--pg-anim-ed-bar)',
    'ed-rule': 'fill: none; stroke: var(--pg-anim-ed-rule); stroke-width: 1',
    'rp-bg': 'fill: var(--pg-anim-rp-page)',
    'rp-bar': 'fill: var(--pg-anim-rp-bar)',
    'ed-frame': 'fill: none; stroke: var(--pg-anim-ed-frame); stroke-width: 1',
    'rp-frame': 'fill: none; stroke: var(--pg-anim-rp-frame); stroke-width: 1',
    'rp-page': 'fill: var(--pg-anim-rp-page)',
    'rp-surface': 'fill: var(--pg-anim-rp-surface)',
    'term-bg': 'fill: var(--pg-anim-term-bg)',
    'term-bar': 'fill: var(--pg-anim-ed-bar)',
    'dot': 'fill: var(--pg-anim-dot)',
    'bar-title': 'font-family: "Source Code Pro", ui-monospace, monospace; font-size: 12.5px',
    'bar-title-ed': 'fill: var(--pg-anim-ed-dim)',
    'bar-title-rp': 'fill: var(--pg-anim-rp-bar-ink)',
    'strip': f'font-size: {STRIP_SIZE}px; fill: var(--pg-anim-ed-ink)',
    's-prompt': 'fill: var(--pg-anim-ed-ink); font-weight: 600',
    's-dim': 'fill: var(--pg-anim-ed-dim)',
    's-accent': 'fill: var(--pg-anim-ed-kw); font-weight: 600',
    's-code': 'fill: var(--pg-anim-ed-ink)',
    's-err': 'fill: var(--pg-anim-term-err); font-weight: 600',
    'prompt': 'fill: none; stroke: var(--pg-anim-ed-kw); stroke-width: 2.2; stroke-linecap: round; stroke-linejoin: round',
    'bullet': 'fill: var(--pg-anim-ed-kw)',
    'bullet-ok': 'fill: var(--pg-anim-term-ok)',
    'tab-title': 'font-size: 13px; fill: var(--pg-anim-ed-ink)',
    'tab-line': 'fill: none; stroke: var(--pg-anim-ed-kw); stroke-width: 2',
    'code': f'font-size: {CODE_SIZE}px; fill: var(--pg-anim-ed-ink); white-space: pre',
    'c-kw': 'fill: var(--pg-anim-ed-kw)',
    'c-str': 'fill: var(--pg-anim-ed-str)',
    'c-ref': 'fill: var(--pg-anim-ed-ref)',
    'c-fn': 'fill: var(--pg-anim-ed-fn)',
    'lineno': 'font-size: 13px; fill: var(--pg-anim-ed-lineno)',
    'cover': 'fill: var(--pg-anim-ed-bg)',
    'caret': 'fill: var(--pg-anim-ed-kw)',
    'hl': 'fill: var(--pg-anim-ed-hl)',
    'hl-ok': 'fill: var(--pg-anim-ed-hl-ok)',
    'cross': 'fill: none; stroke: var(--pg-anim-term-err); stroke-width: 2.4; stroke-linecap: round',
    'squiggle': 'fill: none; stroke: var(--pg-anim-term-err); stroke-width: 1.6',
    'arrow': 'fill: none; stroke: var(--pg-anim-accent); stroke-width: 4; stroke-linecap: butt; stroke-linejoin: miter',
    'ink': 'fill: var(--pg-anim-rp-ink)',
    'narr': 'fill: var(--pg-anim-rp-narr)',
    'muted': 'fill: var(--pg-anim-rp-muted)',
    'accent': 'fill: var(--pg-anim-accent)',
    'accent-line': 'stroke: var(--pg-anim-accent); stroke-width: 2',
    'rule': 'stroke: var(--pg-anim-rp-border); stroke-width: 1',
    'card': 'fill: var(--pg-anim-rp-surface); stroke: var(--pg-anim-rp-border); stroke-width: 1',
    'passed': 'fill: var(--pg-anim-passed)',
    'changed': 'fill: var(--pg-anim-changed)',
    'added': 'fill: var(--pg-anim-added)',
    'fill-passed': 'fill: var(--pg-anim-passed)',
    'fill-failed': 'fill: var(--pg-anim-failed)',
    'fill-xfailed': 'fill: var(--pg-anim-xfailed)',
    'fill-changed': 'fill: var(--pg-anim-changed-line)',
    'fill-added': 'fill: var(--pg-anim-added-line)',
    'fill-removed': 'fill: var(--pg-anim-removed-line)',
    'removed': 'fill: var(--pg-anim-removed)',
    'strike': 'stroke: var(--pg-anim-rp-muted); stroke-width: 1.3',
    's-ok': 'fill: var(--pg-anim-term-ok); font-weight: 600',
    'chip-added': 'fill: var(--pg-anim-added-tint); stroke: var(--pg-anim-added-line); stroke-width: 1',
    'stroke-passed': 'fill: none; stroke: var(--pg-anim-passed); stroke-width: 1.8; stroke-linecap: round; stroke-linejoin: round',
    'stroke-muted': 'fill: none; stroke: var(--pg-anim-rp-muted); stroke-width: 1.6; stroke-linecap: round; stroke-linejoin: round',
    'stroke-dim': 'fill: none; stroke: var(--pg-anim-ed-dim); stroke-width: 1.6; stroke-linecap: round; stroke-linejoin: round',
    'stroke-white': 'fill: none; stroke: #fff; stroke-width: 2.2; stroke-linecap: round; stroke-linejoin: round',
    'fill-glyph-ok': 'fill: #3fa34d',
    'stroke-glyph-fail': 'fill: none; stroke: #e5484d; stroke-width: 3.2; stroke-linecap: round',
    'ul-actor': 'stroke: var(--pg-anim-term-actor); stroke-width: 1.2',
    'ul-object': 'stroke: var(--pg-anim-term-object); stroke-width: 1.2',
    'ul-object-hover': 'stroke: var(--pg-anim-term-object-ink); stroke-width: 2.2',
    'term-box': 'fill: none; stroke: var(--pg-anim-term-box); stroke-width: 1.5',
    'ins-bg': 'fill: var(--pg-anim-added-tint-strong)',
    'ins': 'fill: var(--pg-anim-added)',
    'tip': 'fill: var(--pg-anim-tip-bg)',
    'tip-ink': 'fill: var(--pg-anim-tip-ink)',
    'cursor': 'fill: #fff; stroke: #1a1d24; stroke-width: 1.3; stroke-linejoin: round',
    'term': 'fill: var(--pg-anim-term-ink); white-space: pre',
    't-ink': 'fill: var(--pg-anim-term-ink)',
    't-dim': 'fill: var(--pg-anim-term-dim)',
    't-ok': 'fill: var(--pg-anim-term-ok)',
    't-err': 'fill: var(--pg-anim-term-err)',
    't-err-b': 'fill: var(--pg-anim-term-err); font-weight: 700',
    'md': 'fill: var(--pg-anim-rp-ink); white-space: pre',
    'md-h': 'fill: var(--pg-anim-accent); white-space: pre',
    'md-dim': 'fill: var(--pg-anim-rp-muted)',
    'md-link': 'fill: var(--pg-anim-accent); font-weight: 600',
    'flash': 'fill: var(--pg-anim-flash)',
    'chip': 'fill: var(--pg-anim-chip)',
    'chip-ink': 'fill: var(--pg-anim-chip-ink)',
    'chip-on': 'fill: var(--pg-anim-accent-strong)',
    'chip-on-ink': 'fill: var(--pg-anim-on-accent)',
    'chip-btn': 'cursor: pointer; outline: none',
    'caption': 'fill: var(--pg-anim-stage-ink)',
}
STYLE = (
    f'    /* Generated by docs/animation/build_animation.py: every animation runs on\n'
    f'       one {PLAYED:g} s loop, so nothing drifts. The light tokens are the default;\n'
    f"       the site's slate scheme switches to the dark ones, and `nox -s animation`\n"
    f'       makes the dark README copy the same way. */\n'
    f'    .pg-anim-svg {{\n{LIGHT}    }}\n'
    f'    [data-md-color-scheme="slate"] .pg-anim-svg {{\n{DARK}    }}\n'
    '    .pg-anim-svg text { font-kerning: none; letter-spacing: 0; word-spacing: 0; }\n'
    + ''.join(
        f'    .{PREFIX}{name} {{ {rules}; }}\n' for name, rules in STYLE_RULES.items()
    )
    + f'    .{PREFIX}chip-btn:hover .{PREFIX}chip {{ fill: var(--pg-anim-chip-hover); }}\n'
    f'    .{PREFIX}chip-btn:focus-visible .{PREFIX}chip, .{PREFIX}chip-btn:focus-visible .{PREFIX}chip-on '
    f'{{ stroke: var(--pg-anim-accent); stroke-width: 2; }}\n'
)

DESCRIPTION = (
    'An AI agent, prompted to make cancelling a paid booking refund it, loads the '
    'pytest-given-authoring skill and writes a narrated pytest test. The test produces the '
    'HTML report, where the steps read as Given, When and Then sentences with glossary terms '
    'underlined, and hovering a term shows its definition. The narration lint flags the then '
    'step, whose code reads the refund without asserting it, and the agent turns it into an '
    'assert. A design spec cites the scenario but still shows it failed: the citations '
    'check finds the stale glyph, and the update turns it to passed. Finally a delta report between two versions shows the '
    'changed step as a word diff, an added scenario and an added glossary term, for people '
    'to review.'
)


def main(out: Path) -> None:
    newline = '\n'
    stills = newline.join(f'    {rule}' for rule in still_rules)
    keyframes = newline.join(f'    {rule}' for rule in keyframe_rules)
    animations = newline.join(f'      {rule}' for rule in animation_rules)
    body = newline.join(f'  {element}' for element in elements)
    svg = (
        f'<svg class="pg-anim-svg" xml:space="preserve" data-loop="{PLAYED:g}" '
        f'viewBox="0 0 {WIDTH} {HEIGHT}" role="img" aria-labelledby="pg-anim-title pg-anim-desc">\n'
        '  <title id="pg-anim-title">From a narrated test to report, glossary, lint, citations and delta</title>\n'
        f'  <desc id="pg-anim-desc">{esc(DESCRIPTION)}</desc>\n'
        f'  <style>\n{STYLE}{stills}\n{keyframes}\n'
        f'    @media (prefers-reduced-motion: no-preference) {{\n{animations}\n    }}\n'
        '  </style>\n'
        '  <defs>\n'
        f'    <filter id="{PREFIX}shadow" x="-10%" y="-10%" width="120%" height="130%" color-interpolation-filters="sRGB">\n'
        '      <feDropShadow dx="0" dy="6" stdDeviation="9" flood-color="#2a1236" flood-opacity="0.18"/>\n'
        '    </filter>\n'
        '  </defs>\n'
        f'{body}\n'
        '</svg>\n'
    )
    out.write_text(svg, encoding='utf-8', newline='\n')
    print(
        f'wrote {out} ({len(svg.encode()) / 1024:.1f} KiB, {len(keyframe_rules)} tracks)'
    )


if __name__ == '__main__':
    main(Path(sys.argv[1]))
