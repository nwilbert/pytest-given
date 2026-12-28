# Lambdas as Deferred Text — Design Spec

✅ [spec/lambda-text](https://nwilbert.github.io/pytest-given/dev/examples/self-report.html#tag=spec/lambda-text) (10 ✅)

## Goal

T-strings for all narrated text. A helper's decorator and a given annotation are written before their
values exist, so there the author wraps the t-string in a lambda whose parameters name the values. A
scenario title never has values, since all cases share it, so there `case` names a parametrize argument:

```python
@scenario(t'{g["Guest"]} books a {case.room_type}')
@when(lambda amount: t'I insert {amount}')
def test_order(size: Annotated[int, given(lambda size: t'an order for {size} ml')]): ...
```

This replaces `pytest_given.Template`, a second template language with the braces of a t-string and
fewer features: no expressions, no term refs.

## Approaches

- **A lambda returning a t-string (chosen for helpers and given annotations).** Python's own scoping supplies the values, and
  `inspect.signature` names them before anything runs, so a misspelled parameter is caught as early as
  a misspelled `Template` placeholder was.
- **`case.<name>` in a t-string (chosen for titles).** An object that exists at import and knows only the
  argument's name. A title is one text for all cases in any syntax, and `case.nights` says so, where a
  lambda's `nights` looks like a value. On a helper it would lose what a lambda can do there: calls,
  conditions and any other expression over the value.
- **A lambda for titles too.** Built first, then dropped: it had to be called once with stand-ins, and to
  be searched for conditions, which would have given every case the text of one.
- **Teach `Template` expressions and term refs.** It would need an evaluator and a namespace, and would
  still be a second syntax.
- **Evaluate a t-string annotation with the parameters in scope.** It works, since Python 3.14
  evaluates annotations lazily, but linters and type checkers report the parameter as undefined, and it
  does nothing for decorators.

## Where the lambda is called

| Place | Parameters name | Called | Interpolates |
|---|---|---|---|
| Helper decorator | the helper's named parameters | on each call, with the call's arguments | anything |
| Given annotation | the test's own parameters, fixtures, defaults and `self` included | after fixture setup, before the test body | anything |

## Titles

A title is written once for all cases, and a skipped case has a title but no values from its fixtures,
so `case.<name>` becomes a placeholder that grouping fills in. It takes a format spec, a conversion or
Boolean phrases, which apply to the value later. An expression or a condition over it is refused with the
fix: parametrize the value as an argument of its own. `case.n is None` can't be refused, since Python asks
the object nothing. A title that chooses a term or its whole text that way reads the same for every case.

## Given annotations

An annotation records values as a t-string step in the body does, so the grouping rules treat both
alike. When setup did not pass, a fixture value may be missing. The annotation's step is then left out,
since the setup's error or skip is what the reader needs, and grouping doesn't compare that case's
steps with the other cases'.

## What is refused

- **A lambda in a test-body step.** The values are in scope there: write the t-string.
- **A lambda on a fixture's `@given`**, as `Template` was.
- **A lambda as a title**, and `case` anywhere else.
- **A lambda that returns anything but a t-string.** An f-string would lose the values.
- **A named function.** `@scenario` or `@when` without its call would otherwise take the test or the
  helper itself as its text. A lambda can call one.
- **A lambda beside an annotation that raises anything but a `NameError`**, such as `module.Missing`.
  Python then evaluates all of the test's annotations without the module's names, and the lambda would
  not find its own. A type imported only under `TYPE_CHECKING` is no problem.
- **`*args`, `**kwargs` and positional-only parameters**, which name no single value.
