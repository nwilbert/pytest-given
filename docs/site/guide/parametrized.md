# Parametrized scenarios

## Grouping

pytest-given groups all cases of a parametrized test into one scenario with a parameter table. The report shows the steps once, taken from the first case that passed (the **baseline case**). Anything that differs between cases becomes a column in the parameter table:

- a parametrize argument
- a t-string value that differs between cases. The step shows a `{name}` placeholder that points to the column, or both phrases of a [Boolean phrase](step-text.md#boolean-phrases).
- an attachment whose content differs between cases. The step shows a badge that points to the column, instead of the content.

A cell shows its value as `str()` prints it, and a Boolean as `true` or `false`.

A case that failed shows its own values and attachments too, for the steps it shares with the baseline case. A cell is empty where the case stopped before the step or took a different path. An attachment that only a failed case has gets a column, without a badge on the step. When only a failed case differs in a term ref, or in a value that isn't a plain variable name, like `{order.total}`, the step keeps the baseline case's text.

The group fails if any case failed. Otherwise it is an `error` if any case is one, an expected failure (`xfailed`) if any case is one, skipped if every case was skipped, and passed if not. When the cases differ in status, the table gets a status column that shows which case is which, with a skipped or xfailed case's reason beside its status. A reason every case of the group's status gives shows beside the group's status instead.

When you give any case a custom ID, with `pytest.param(..., id=...)` or with `ids=` on a mark or a fixture, the table starts with a `case ID` column. It shows each case's ID as pytest prints it, so `test_overlap[touching-edges]` in a failure summary points straight at its row. Without any custom ID, the column is left out, since generated IDs only repeat the values.

The columns appear in the order the narration first shows them: the scenario title, then the steps from top to bottom, so inputs come before outcomes.

When the exact value matters, as with a padded or an empty string, narrate it with `{name!r}`. The column then shows each value's repr, with its quotes, and the HTML report sets it in a monospace font so that its whitespace is easy to see. `!a` does the same.

```python
@scenario('Pricing')
@pytest.mark.parametrize('euros,affordable', [(1, False), (2, True), (3, True)])
def test_pricing(machine, euros, affordable):
    with when(t'I insert ${euros}'):
        can_buy = euros >= machine['price']
    with then(t'a coffee {affordable:is affordable|is too expensive}'):
        assert can_buy == affordable
```

## Scenario titles

To show a parametrize argument in the scenario title, write the title as a t-string and name the argument with `case`:

```python
from pytest_given import case, scenario

@scenario(t'Brew {case.cup_size} ml')
@pytest.mark.parametrize('cup_size', [200, 300])
def test_brew(cup_size):
    ...
```

All cases share one title, so the report shows the argument's name in it, `Brew {cup_size} ml`, and the values in the parameter table.

The title is written before any case runs, so `case.cup_size` has a name but no value:

- **A format is fine:** `{case.cup_size:.1f}`, `{case.cup_size!r}` and [Boolean phrases](step-text.md#boolean-phrases) such as `{case.paid:paid|unpaid}` apply once there are values.
- **An expression isn't:** `{case.cup_size * 2}` or `{case.cup.name}` raises `PytestGivenError`. If the title needs another value, add a parametrize argument for it.
- **Glossary handles work too:** `t'{g["Barista"]} brews {case.cup_size} ml'`.

Without `case`, as in `t'Brew {cup_size} ml'`, Python raises a `NameError`, because `cup_size` doesn't exist outside the test. With `case`, a name that isn't a parametrize argument of the test raises `PytestGivenError` at collection.

## Declining the merge

Grouping only works when all cases have the same steps, with different values. If the steps really differ from case to case, add `group_parametrized=False` to `@scenario`.

Each case then becomes its own scenario, without a parameter table. Its title ends with the parametrize ID, like `Brew 200 ml [200]` for the example above. A title with `case` gets its values filled in first; a plain-string title gets the ID added the same way. Every case gets the ID, even if its title already shows its values. The JSON report records the title without the ID, and the case's ID and node ID in its `case_identity`.

`group_parametrized=False` on a test that isn't parametrized raises an error at collection.

## Rejected authoring forms

Some ways of writing a parametrized test would make the grouped scenario show the wrong text. pytest-given rejects them: the run fails, no report is written, and the error message tells you how to fix it.

| # | Rejected | Fix |
|---|---|---|
| 1 | A plain string (usually an f-string) whose text differs between cases | Use a t-string, so the changing part becomes a placeholder instead of showing the first case's text |
| 2 | A changing t-string value that isn't a plain variable name, like `t'{cup_size * 0.01}'` or `t'{m.balance}'` | Assign it to a local variable and use that in the t-string. A lambda has no local variables, so write that step in the body of the helper or test instead. If a `then` computes its expected outcome this way, parametrize the outcome as its own column instead |
| 3 | A t-string value named after a parametrize argument, when the variable no longer holds that argument's value | If you reassigned the variable, give the new value a new name. If the test changed the value in place, assign the result to a new variable and use that |
| 4 | A term ref that names a different term or reads differently between cases, including one that takes its text from a parametrize argument | Keep the term ref and the value apart: `given(t"{pg['Customer']} {name} places an order")` |
| 5 | A step whose `attach` labels differ between cases | Keep the labels the same and let only the content differ; the parameter table gets a column for it |
| 6 | Cases whose steps differ in any other way: different steps, different wording, a different t-string expression, or different pins. A case that didn't pass is compared only up to the step where it stopped or took a different path | Add `group_parametrized=False` to `@scenario` so each case becomes its own scenario. For pins that differ, pin the step to one sentence instead |
| 7 | A scenario title with [Boolean phrases](step-text.md#boolean-phrases), when a case that passed binds the argument to anything but a `bool`, or it has a conversion | Parametrize a Boolean, or drop the phrases and let the column hold the value |
| 8 | A case with `id=pytest.HIDDEN_PARAM` and a case with `id=''` in the same parametrize. Both have the case ID `''`, which the parameter table names a row by | Give one of them an `id`, or add `group_parametrized=False` to `@scenario` |
