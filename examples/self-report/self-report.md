# pytest-given Self-Report

## ✓ `pytest-given report --report-url` re-renders a saved «report» for another URL
`tests/integration/test_cli.py::test_cli_report_url_replaces_the_saved_one` · spec/citations

- **given** a saved «report» served from `/dev/`
- **when** it is re-rendered with `--report-url` set to `/1.0/`
- **then** the command succeeds
- **then** the copy buttons' «citations» link the `/1.0/` URL

## ✓ A subcommand that cannot do its job exits 2, never 1 · 4 cases
`tests/integration/test_cli.py::test_a_subcommand_that_cannot_do_its_job_exits_2` · diagnostics

- **given** a directory whose only files are `doc.md` and `taken.txt`
- **when** pytest-given runs {command_line}
- **then** it exits 2
- **then** it prints an error to stderr

| command_line |
|---|
| report missing.json |
| delta missing.json after.json |
| citations check doc.md --report missing.json |
| skills install --dest taken.txt |

## ✓ `pytest-given report` refuses a «report» of another schema version
`tests/integration/test_cli.py::test_cli_refuses_a_report_of_another_schema_version` · spec/report-schema-validation

- **given** a saved «report» whose metadata names no schema version
- **when** `pytest-given report` renders it
- **then** it exits 2
- **then** stderr is one line naming the version it reads and how to regenerate the report

## ✓ A `pytest-given report` that cannot read its input removes the earlier «report» · 2 cases
`tests/integration/test_cli.py::test_cli_input_that_cannot_be_read_also_discards_the_stale_report` · diagnostics

- **given** a «report» left by an earlier render
- **when** a JSON file that is {flaw} is rendered to it
- **then** the command exits 2
- **then** the earlier «report» is removed, as it would read as current

| flaw |
|---|
| missing |
| not JSON |

## ✓ `pytest-given report --glossary-only` renders only the «glossary»
`tests/integration/test_cli.py::test_cli_glossary_only_renders_just_the_glossary`

- **given** a saved «report» with a «scenario» and a «glossary»
- **when** it is re-rendered with `--glossary-only`
- **then** the command succeeds
- **then** the page shows only the «glossary», and no «scenario»
- **then** the JSON «report» is unchanged

## ✓ `pytest-given report` copies the images of a saved «report» beside the document it writes
`tests/integration/test_cli.py::test_cli_report_copies_the_images` · spec/image-attachments

- **given** a saved «report» that names its image `shots/page.png`
- **when** it is rendered as HTML into another directory
- **then** the command succeeds
- **then** the image is in `page.html.attachments/`, named by its hash
- **then** the HTML shows it from there

## ✓ `pytest-given report` warns about an image whose file is missing, and shows its label instead
`tests/integration/test_cli.py::test_cli_report_warns_about_a_missing_image` · spec/image-attachments

- **given** a saved «report» moved without its image
- **when** it is rendered as HTML
- **then** the command succeeds, with a warning that names the file
- **then** the HTML has no image, but its label where the image would be

## ✓ `pytest-given report` refuses an image that does not match its recorded hash
`tests/integration/test_cli.py::test_cli_report_refuses_a_changed_image` · validation, spec/image-attachments

- **given** a saved «report» whose image was replaced afterwards
- **when** it is rendered as HTML
- **then** the command exits 2 and writes nothing
- **then** the error names the file, the recorded hash and the one found

## ✓ The `citations` exit code says whether a «citation finding» remains, so CI can gate on it · 5 cases
`tests/integration/test_cli_citations.py::test_the_citations_exit_code_says_whether_a_finding_remains` · spec/citations

- **given** a document with a «citation» that is {citation}
    - 📎 document — *see parameter table*
- **given** a JSON «report» that is {report_state}
- **when** `pytest-given citations` {command} runs on the document
- **then** it exits {exit_code}
- **then** the document {is rewritten / is left alone}

| citation | document | report_state | command | exit_code | rewritten |
|---|---|---|---|---|---|
| current | document | readable | check | 0 | false |
| stale | document | readable | check | 1 | false |
| stale | document | readable | update | 0 | true |
| of a gone scenario | document | readable | update | 1 | true |
| stale | document | unreadable | update | 2 | false |

- **current, readable, check, 0, false** — document:
    ```
    ✅ [Pay by card](https://example.org/report.html#scenario=t.py::test_pay)
    ```

- **stale, readable, check, 1, false** — document:
    ```
    ✓ [old](https://example.org/report.html#scenario=t.py::test_pay)
    ```

- **stale, readable, update, 0, true** — document:
    ```
    ✓ [old](https://example.org/report.html#scenario=t.py::test_pay)
    ```

- **of a gone scenario, readable, update, 1, true** — document:
    ```
    ✅ [Gone](https://example.org/report.html#scenario=t.py::test_gone)
    ```

- **stale, unreadable, update, 2, false** — document:
    ```
    ✓ [old](https://example.org/report.html#scenario=t.py::test_pay)
    ```

## ✓ `citations` refuses documents that never link the «report», rather than passing them
`tests/integration/test_cli_citations.py::test_documents_that_never_link_the_report_are_refused` · spec/citations

- **given** a document whose «citation» links another URL
    - 📎 document:
        ```
        ✅ [Pay by card](https://example.org/dev/report.html#scenario=t.py::test_pay)
        ```
- **given** a JSON «report» served from https://example.org/report.html
- **when** `pytest-given citations check` runs on the document
- **then** it exits 2, as for a report it cannot read
- **then** the error names the URL it looked for

## ✓ Without `--report`, `citations` reads the JSON «report» at `given-report/report.json`
`tests/integration/test_cli_citations.py::test_citations_without_report_reads_the_default_json_report`

- **given** a JSON «report» at `given-report/report.json`
- **given** a document with a stale «citation»
    - 📎 document:
        ```
        ✓ [old](https://example.org/report.html#scenario=t.py::test_pay)
        ```
- **when** `pytest-given citations update` runs on it without `--report`
- **then** it exits 0
- **then** the «citation» reads what that report says

## ✓ `citations check --list` prints every «report link», its findings under it
`tests/integration/test_cli_citations.py::test_check_list_prints_every_report_link_with_its_findings` · spec/citations-list

- **given** a document with two «citations», one of them stale, and a plain «report link»
    - 📎 document:
        ```
        # Paying
        ✅ [Pay by card](https://example.org/report.html#scenario=t.py::test_pay) and ✓ [Refund](https://example.org/report.html#scenario=t.py::test_refund)
        See [refunds](https://example.org/report.html#scenario=t.py::test_refund) and [elsewhere](https://other.org/)
        ```
- **given** a JSON «report» of its scenarios
- **when** `pytest-given citations check --list` runs on the document
    - 📎 output:
        ```
        docs/spec.md:2: ✅ scenario t.py::test_pay
        docs/spec.md:2: ✓ scenario t.py::test_refund
            stale glyph
                ✓ → ✅
        docs/spec.md:3: link scenario t.py::test_refund
        citations: 1 finding; `citations update` fixes 1
        ```
- **then** each «report link» is a line, with each finding indented under its own
- **then** it exits 1 for the finding

## ✓ `--covering` leaves «report links» out of the list but still counts their findings
`tests/integration/test_cli_citations.py::test_covering_still_counts_the_findings_it_leaves_out` · spec/citations-list

- **given** a document whose stale «citation» cites `test_refund`, not `test_pay`
    - 📎 document:
        ```
        # Paying
        ✅ [Pay by card](https://example.org/report.html#scenario=t.py::test_pay) and ✓ [Refund](https://example.org/report.html#scenario=t.py::test_refund)
        See [refunds](https://example.org/report.html#scenario=t.py::test_refund) and [elsewhere](https://other.org/)
        ```
- **given** a JSON «report» of its scenarios
- **when** `pytest-given citations check --covering` names `test_pay`
    - 📎 output:
        ```
        docs/spec.md:2: ✅ scenario t.py::test_pay
        citations: 1 finding, 1 of them left out by --covering; `citations update` fixes 1
        ```
- **then** only the «citation» of `test_pay` is listed
- **then** the summary counts the finding it left out
- **then** it exits 1 for that finding

## ✓ `pytest-given coverage` prints each «sentence»'s «coverage»
`tests/integration/test_cli_coverage.py::test_coverage_prints_each_sentences_scenarios` · spec/report-schema-validation

- **given** a «report» whose «story» has a covered, an uncovered and an untracked «sentence»
- **when** `pytest-given coverage` reads it
- **then** stdout lists every «sentence» once, with its scenarios
- **then** it exits 1, naming how many tracked «sentence»s have no scenario

## ✓ `pytest-given delta` writes a «delta report» as JSON and HTML, and exits 0 whether or not anything changed · 2 cases
`tests/integration/test_cli_delta.py::test_delta_writes_a_delta_json_and_html_and_exits_0` · delta, spec/delta-report

- **given** a before «report» with a scenario titled "Pay by card"
- **given** an after «report» that titles it "{after_title}"
- **when** `pytest-given delta` compares the two
- **then** it exits 0
- **then** the delta JSON lists {listed} changed scenarios
- **then** the delta HTML is written beside it

| after_title | listed |
|---|---|
| Pay by card | 0 |
| Pay by credit card | 1 |

## ✓ With one output flag, `pytest-given delta` writes only that output
`tests/integration/test_cli_delta.py::test_one_output_flag_writes_only_that_output` · delta, spec/delta-report

- **given** a before and an after «report»
- **when** `pytest-given delta` compares them with `--html out/d.html` alone
- **then** it exits 0
- **then** it writes the HTML to out/d.html
- **then** it writes neither default output

## ✓ A delta JSON passed alone re-renders its HTML and stays unchanged
`tests/integration/test_cli_delta.py::test_a_delta_json_alone_rerenders_the_html_only` · delta, spec/delta-report

- **given** a delta JSON listing one removed «scenario», without its HTML
- **when** `pytest-given delta` is passed that delta JSON alone
- **then** it exits 0
- **then** it writes the delta HTML
- **then** the delta JSON is unchanged
- **then** it names only the HTML it wrote, and counts the listed changes

## ✓ A «delta report» of two pytest-given versions warns, naming both
`tests/integration/test_cli_delta.py::test_version_warnings_go_to_stderr` · delta, spec/delta-report

- **given** a before «report» written by pytest-given 0.1.0
- **given** an after «report» written by pytest-given 0.2.0
- **when** `pytest-given delta` compares them
- **then** it still exits 0
- **then** one warning on stderr names both versions

## ✓ Without a before commit SHA, a «rename log» entry applies whatever its rev, with one warning
`tests/integration/test_cli_delta.py::test_a_before_report_without_a_sha_applies_every_entry_with_one_warning` · delta, spec/delta-report

- **given** a «rename log» entry whose rev is tag v1
- **given** a before «report» without a commit SHA, holding the old test
- **when** `pytest-given delta` compares it with an after report of the renamed test
- **then** one warning says every entry with a rev applies
- **then** the entry pairs the two, so the «scenario» reads as changed

## ✓ Each side of a «delta report» is labelled with the highest git tag on its commit, unless a label is passed · 2 cases
`tests/integration/test_cli_delta.py::test_each_side_is_labelled_with_its_highest_tag_unless_a_label_is_passed` · delta, spec/delta-report

- **given** a before «report» of the commit tagged v1, and an after one of the commit tagged v1.9 and v1.10
- **when** `pytest-given delta` compares them {with \`--after-label next\` / without a label}
- **then** the before side is labelled v1
- **then** the after side is labelled {after_label}

| label_passed | after_label |
|---|---|
| false | v1.10 |
| true | next |

## ✓ A «delta report» is titled by `--title`, or else by the title of the after «report» · 2 cases
`tests/integration/test_cli_delta.py::test_the_delta_is_titled_by_title_or_else_by_the_after_report` · delta, spec/delta-report

- **given** an after «report» titled "Shop"
- **when** `pytest-given delta` compares it to a before one, with the extra arguments {extra_args}
- **then** the delta is titled "{shown}"

| extra_args | shown |
|---|---|
| \[\] | Shop |
| \['--title', 'Shop changes for v2'\] | Shop changes for v2 |

## ✓ A replaced image marks its «scenario» changed, and the «delta report» shows both images
`tests/integration/test_cli_delta.py::test_a_changed_image_is_shown_on_both_sides` · delta, spec/image-attachments

- **given** two «reports» whose «scenario» attaches `page.png`, each beside its own version of that file
- **when** `pytest-given delta` compares the two
- **then** it exits 0
- **then** the scenario changed in its attachments, with no line diff
- **then** the delta JSON and HTML each keep both images in their own folder
- **then** the HTML shows the before image, then the after image

## ✓ An image that is the same in both «reports» leaves its «scenario» unchanged
`tests/integration/test_cli_delta.py::test_the_same_image_leaves_its_scenario_unchanged` · delta, spec/image-attachments

- **given** two «reports» whose screenshots are the same, byte for byte
- **when** `pytest-given delta` compares the two
- **then** it exits 0
- **then** it lists no scenario, and stores no image

## ✓ `skills install` removes what no bundled file accounts for, the directories it empties included
`tests/integration/test_cli_skills.py::test_install_prunes_directories_emptied_by_stale_file_removal`

- **given** installed skills holding a stale file two directories deep
- **when** skills install runs again
- **then** it succeeds
- **then** the stale file and both directories it emptied are gone
- **then** a bundled file beside them stays in place

## ✓ `skills install` removes a link among the bundled skills, never deleting or writing through it
`tests/integration/test_cli_skills.py::test_install_removes_a_link_where_a_skill_directory_goes`

- **given** a skill directory that is a link to a directory of other files
- **when** skills install runs
- **then** it succeeds
- **then** the files the link pointed at are all still there, unchanged
- **then** the skill directory is a real one, holding the bundled skill

## ✓ A «scenario» reaches the «report» with its «tags» and «term refs»
`tests/integration/test_plugin.py::test_a_scenario_reaches_the_report_with_its_tags_and_term_refs`

- **given** a «scenario» with a «tag», whose «step» names a «glossary» term
    - 📎 suite:
        ```
        from pytest_given import Glossary, scenario, given, when, then

        g = Glossary()
        guest = g.actor('Guest')

        @scenario("Check in", tags=["smoke"])
        def test_check_in():
            with given(t"a {guest} at the desk"):
                keys = 0
            with when("the desk hands over a key"):
                keys += 1
            with then("the guest holds one key"):
                assert keys == 1
        ```
- **when** the suite runs with a JSON `--given-report`
- **then** the test passes
- **then** the «scenario» carries its title, its «tag» and its three «steps»
- **then** the given «step» holds a «term ref» to the term

## ✓ A JSON «report» records its kind and the schema version of its shape
`tests/integration/test_plugin.py::test_the_json_report_records_its_kind_and_schema_version` · delta, spec/delta-report

- **given** a suite with one «scenario»
- **when** the suite runs with a JSON `--given-report`
- **then** the «report»'s `metadata.kind` is `report` and its `metadata.schema_version` is this pytest-given's `REPORT_SCHEMA_VERSION`

## ✓ A chained failure reports the frames of its own error, and its cause apart
`tests/integration/test_plugin.py::test_chained_failure_keeps_the_frames_of_its_own_error` · validation

- **given** a «scenario» failing through a cause
- **when** the suite fails and the report is written
- **then** the error's frames hold the line that raised it
- **then** the cause is reported apart, with the sentence leading on to the error

## ✓ A «scenario» failing on a pytest-given refusal points pytest's one-line traceback at the test, not at pytest-given
`tests/integration/test_plugin.py::test_refusal_frame_points_at_the_test` · validation

- **given** a suite that nests across phases and mistypes a term
    - 📎 suite:
        ```

            from pytest_given import Glossary, given, scenario, when

            g = Glossary()
            g.actor('Guest')

            @scenario('nested across phases')
            def test_nest():
                with given('a machine'):
                    with when('it brews'):
                        pass

            @scenario('a mistyped term')
            def test_lookup():
                with given('a guest'):
                    g['Gust']
        ```
- **when** the suite runs with pytest's one-line tracebacks
- **then** both scenarios fail
- **then** each failure's line is in the test module

## ✓ The «report» lists «scenario»s by file, then by line, whatever order pytest ran them in
`tests/integration/test_plugin.py::test_the_report_lists_scenarios_by_file_and_line` · spec/xdist-reports

- **given** test_b.py with one scenario
- **given** test_a.py with a scenario method above a scenario function
- **when** the suite runs with test_b.py named before test_a.py
- **then** test_a.py's scenarios come first, in the order the file declares them

## ✓ A test without `@scenario` stays out of the «report»
`tests/integration/test_plugin.py::test_unannotated_test_not_in_report`

- **given** a suite whose only test is undecorated
- **when** the suite runs with a JSON `--given-report`
- **then** the test itself passes
- **then** the «report» holds no «scenario»

## ✓ A «step fixture» is «grafted» in as a given «step»
`tests/integration/test_plugin.py::test_step_fixture_appears_as_given_step`

- **given** a «scenario» consuming a «step fixture»
    - 📎 suite:
        ```
        import pytest
        from pytest_given import scenario, given, then

        @pytest.fixture
        @given("a prepared value")
        def value():
            return 42

        @scenario("Fixture test")
        def test_fixture(value):
            with then(f"value is {value}"):
                assert value == 42
        ```
- **when** the suite runs with a JSON `--given-report`
- **then** the test passes
- **then** the «step» from the fixture leads the recorded steps

## ✓ A «scenario» is timed from past its «step fixture» setup
`tests/integration/test_plugin.py::test_a_scenario_is_timed_from_past_its_step_fixture_setup`

- **given** a «scenario» whose «step fixture» takes half a second
    - 📎 suite:
        ```
        import time
        import pytest
        from pytest_given import scenario, given, then

        @pytest.fixture
        @given("a slow arrangement")
        def slow():
            time.sleep(0.5)
            return 1

        @scenario("Quick body")
        def test_quick(slow):
            with then("it is one"):
                assert slow == 1
        ```
- **when** the suite runs with a JSON `--given-report`
- **then** the test passes
- **then** the recorded duration leaves out the half second of setup

## ✓ The «cases» of a «parametrized scenario» become one «scenario» with a «parameter table»
`tests/integration/test_plugin.py::test_parametrized_test_as_table` · parametrization

- **given** a «parametrized scenario» over two «cases»
    - 📎 suite:
        ```
        import pytest
        from pytest_given import scenario, given, when, then

        @scenario("Param test", tags=["math"])
        @pytest.mark.parametrize("a,b,expected", [(1, 2, 3), (2, 3, 5)])
        def test_add(a, b, expected):
            with given(t"a={a} and b={b}"):
                pass
            with then(t"sum is {expected}"):
                assert a + b == expected
        ```
- **when** the suite runs with a JSON `--given-report`
- **then** both cases pass
- **then** the two runs collapse into one «scenario»
- **then** the «parameter table» holds a param column per argument
- **then** it holds one row per «case», with that row's values
- **then** the grouped steps carry a placeholder per matching name

## ✓ A «parameter table» names its rows by their «case IDs» when any is custom · 2 cases
`tests/integration/test_plugin.py::test_a_parameter_table_names_its_rows_by_their_case_ids` · parametrization, spec/parameter-table-case-ids

- **given** a «parametrized scenario» whose first «case» is written {first_case}, the other left to pytest
- **when** the suite runs with a Markdown `--given-report`
- **then** both cases pass
- **then** the «parameter table» case ID column is {id_column}
- **then** a shown column puts the custom «case ID» beside the generated one

| first_case | id_column |
|---|---|
| pytest.param(20, False, id="touching-edges") | shown |
| (20, False) | omitted |

## ✓ A «parameter table» shows a value as it was before the test changed something inside it
`tests/integration/test_plugin.py::test_a_value_changed_in_its_nested_contents_is_shown_as_it_was_at_setup` · parametrization

- **given** a «parametrized scenario» whose «given annotation» shows an order, and whose body adds an item to the list in that order
    - 📎 suite:
        ```
        from typing import Annotated

        @scenario('Ordering')
        @pytest.mark.parametrize('order', [{'items': []}, {'items': ['mocha']}])
        def test_order(
            order: Annotated[dict, given(lambda order: t'the order {order}')],
        ):
            with then('it takes another item'):
                order['items'].append('latte')
        ```
- **when** the suite runs with a JSON `--given-report`
- **then** the table shows the orders without the added item
- **then** the given «step» points at their column

## ✓ A refusal on a run that writes no «report» does not claim one was skipped
`tests/integration/test_plugin.py::test_a_grouping_error_without_sinks_does_not_say_report_not_written` · validation

- **given** a suite whose narration varies across parametrize cases
- **when** the suite runs with no --given-\* output flag
- **then** the refusal is reported without claiming a report was skipped

## ✓ A refused run discards the previous run's «report»
`tests/integration/test_plugin.py::test_a_grouping_error_discards_the_previous_report` · validation

- **given** a suite whose narration varies across parametrize cases
    - 📎 suite:
        ```
        import pytest
        from pytest_given import scenario, when

        @scenario("Brew")
        @pytest.mark.parametrize("cup_size", [200, 350])
        def test_brew(cup_size):
            with when(f"it brews {cup_size} ml"):
                assert cup_size > 0
        ```
- **given** a «report» on disk from a previous run
- **when** the suite runs with those output flags
- **then** the run says no report was written, naming the file
- **then** the stale files are gone rather than left reading as current

## ✓ A pytest-given refusal fails the run and writes no «report», also where pytest counts the test as an expected failure
`tests/integration/test_plugin.py::test_a_refusal_under_xfail_fails_the_run_and_writes_no_report` · validation

- **given** a «scenario» marked xfail that attaches outside every «step»
    - 📎 suite:
        ```
        import pytest
        from pytest_given import attach, scenario

        @scenario("Attaches too early")
        @pytest.mark.xfail(reason="planned")
        def test_early():
            attach("log", "too early")
        ```
- **when** the suite runs with a JSON `--given-report`
- **then** pytest counts the test xfailed, and the run fails all the same
- **then** no «report» is written, and the summary names the test and what pytest-given refused

## ✓ A «step» written without its `with` fails the «scenario»
`tests/integration/test_plugin.py::test_a_step_that_is_never_opened_fails_the_scenario` · validation

- **given** a «scenario» whose body calls `given(...)` without a `with`, and whose assertions hold
    - 📎 suite:
        ```
        from pytest_given import given, scenario, then, when

        @scenario("Buying a coffee")
        def test_buy():
            given("a machine with 10 coffees")
            coffees = 10
            with when("I buy a coffee"):
                coffees -= 1
            with then("9 coffees are left"):
                assert coffees == 9
        ```
- **when** the suite runs with a JSON `--given-report`
- **then** the test fails, naming the «step» and the missing `with`
- **then** no «report» is written

## ✓ A «source link» value that cannot work stops the run before it collects · 2 cases
`tests/integration/test_plugin.py::test_a_source_link_that_cannot_work_fails_before_the_suite_runs` · validation

- **given** a suite that would otherwise pass
    - 📎 suite:
        ```
        from pytest_given import scenario, then

        @scenario("Brew")
        def test_brew():
            with then("it brews"):
                assert True
        ```
- **when** the suite runs with {value} for `--given-source-link`
- **then** the run ends as a usage error, saying {error}
- **then** no test ran

| case ID | value | error |
|---|---|---|
| misspelled-preset | bogus | Unknown --given-source-link preset |
| unknown-variable | {bogus} | Unknown source-link template variable |

## ✓ An unknown «source link» preset in an ini reports the ini name
`tests/integration/test_plugin.py::test_an_unknown_source_link_preset_in_an_ini_names_the_ini` · validation

- **given** a suite configured through the ini rather than the flag
- **when** the suite runs with an HTML report
- **then** the error names the ini setting, not a flag the user never typed

## ✓ A «report» that fails to render leaves no report behind, not even the previous one
`tests/integration/test_plugin.py::test_a_render_failure_leaves_no_half_replaced_report` · validation

- **given** a suite with one «scenario»
- **given** a «report» pair on disk from a previous run
- **when** the run trips a «renderer» failure
- **then** the run fails, saying no report was written
- **then** neither the stale pair nor a half-written new one survives

## ✓ A fixture failing in setup or teardown records an error on its «scenario» · 2 cases
`tests/integration/test_plugin.py::test_a_failing_fixture_records_an_error` · spec/language-neutral-schema

- **given** a «scenario» whose fixture raises in {phase}
    - 📎 suite — *see parameter table*
- **when** the suite runs with a JSON `--given-report`
- **then** pytest counts {passed} passed and one error
- **then** the «report» holds the «scenario», marked an error with the fixture's error

| phase | suite | passed |
|---|---|---|
| setup | suite | 0 |
| teardown | suite | 1 |

- **setup, 0** — suite:
    ```
    import pytest
    from pytest_given import scenario, given, then

    @pytest.fixture
    def resource():
        raise RuntimeError("fixture boom")
        yield 1

    @scenario("Fixture fails")
    def test_a(resource):
        with given("a resource"):
            value = resource
        with then("it is one"):
            assert value == 1
    ```

- **teardown, 1** — suite:
    ```
    import pytest
    from pytest_given import scenario, given, then

    @pytest.fixture
    def resource():
        yield 1
        raise RuntimeError("fixture boom")

    @scenario("Fixture fails")
    def test_a(resource):
        with given("a resource"):
            value = resource
        with then("it is one"):
            assert value == 1
    ```

## ✓ `@given` and `@pytest.fixture` make a «step fixture» in either order · 4 cases
`tests/integration/test_plugin.py::test_given_and_pytest_fixture_stack_in_either_order`

- **given** a fixture decorated {order}, whose body ends in {body}
    - 📎 suite — *see parameter table*
- **when** the suite runs with a JSON `--given-report`
- **then** the «scenario» starts with the given «step» and its child

| order | body | suite |
|---|---|---|
| fixture first | return 3 | suite |
| given first | return 3 | suite |
| fixture first | yield 3 | suite |
| given first | yield 3 | suite |

- **fixture first, return 3** — suite:
    ```
    import pytest
    from pytest_given import given, scenario, then

    @pytest.fixture
    @given("a shop")
    def shop():
        with given("3 items on the shelf"):
            pass
        return 3

    @scenario("Shopping")
    def test_shop(shop):
        with then("there are 3 items"):
            assert shop == 3
    ```

- **given first, return 3** — suite:
    ```
    import pytest
    from pytest_given import given, scenario, then

    @given("a shop")
    @pytest.fixture
    def shop():
        with given("3 items on the shelf"):
            pass
        return 3

    @scenario("Shopping")
    def test_shop(shop):
        with then("there are 3 items"):
            assert shop == 3
    ```

- **fixture first, yield 3** — suite:
    ```
    import pytest
    from pytest_given import given, scenario, then

    @pytest.fixture
    @given("a shop")
    def shop():
        with given("3 items on the shelf"):
            pass
        yield 3

    @scenario("Shopping")
    def test_shop(shop):
        with then("there are 3 items"):
            assert shop == 3
    ```

- **given first, yield 3** — suite:
    ```
    import pytest
    from pytest_given import given, scenario, then

    @given("a shop")
    @pytest.fixture
    def shop():
        with given("3 items on the shelf"):
            pass
        yield 3

    @scenario("Shopping")
    def test_shop(shop):
        with then("there are 3 items"):
            assert shop == 3
    ```

## ✓ A «step fixture» refuses «steps» and «attachments» in its teardown · 2 cases
`tests/integration/test_plugin.py::test_step_fixture_teardown_refuses_steps_and_attachments` · validation

- **given** a «step fixture» that adds a {late} after its yield
    - 📎 suite — *see parameter table*
- **when** the suite runs
- **then** the test passes but its teardown errors with a PytestGivenError

| late | suite |
|---|---|
| step | suite |
| attachment | suite |

- **step** — suite:
    ```
    import pytest
    from pytest_given import scenario, given, then, attach

    @pytest.fixture
    @given("a thing")
    def thing():
        yield 1
        with given("a late step"): pass

    @scenario("Teardown raises")
    def test_use(thing):
        with then("it is one"):
            assert thing == 1
    ```

- **attachment** — suite:
    ```
    import pytest
    from pytest_given import scenario, given, then, attach

    @pytest.fixture
    @given("a thing")
    def thing():
        yield 1
        attach("late", "data")

    @scenario("Teardown raises")
    def test_use(thing):
        with then("it is one"):
            assert thing == 1
    ```

## ✓ A fixture takes only `@given`, never `@when` or `@then` · 2 cases
`tests/integration/test_plugin.py::test_a_fixture_takes_only_given` · validation

- **given** a fixture decorated with @{decorator}
    - 📎 suite — *see parameter table*
- **when** the suite runs
- **then** a PytestGivenError points at @given

| decorator | suite |
|---|---|
| when | suite |
| then | suite |

- **when** — suite:
    ```
    import pytest
    from pytest_given import scenario, then, when

    @pytest.fixture
    @when("a coin is inserted")
    def coin():
        return 2

    @scenario("uses the fixture")
    def test_use(coin):
        with then("the coin is 2"):
            assert coin == 2
    ```

- **then** — suite:
    ```
    import pytest
    from pytest_given import scenario, then, then

    @pytest.fixture
    @then("a coin is inserted")
    def coin():
        return 2

    @scenario("uses the fixture")
    def test_use(coin):
        with then("the coin is 2"):
            assert coin == 2
    ```

## ✓ A «scenario title» naming an argument the test does not parametrize stops the run before any test · 2 cases
`tests/integration/test_plugin.py::test_a_title_naming_no_parametrize_argument_stops_the_run` · parametrization, spec/lambda-text, validation

- **given** a «scenario title» that names `case.cup_size`, on a test that parametrizes {parametrized}
    - 📎 suite — *see parameter table*
- **when** the suite runs
- **then** the run ends as a usage error, saying {error}
- **then** the error names the argument and the test
- **then** no test ran

| parametrized | suite | error |
|---|---|---|
| nothing | suite | the test is not parametrized |
| cup | suite | does not match any parametrize column (have: \['cup'\]) |

- **nothing, the test is not parametrized** — suite:
    ```
    import pytest
    from pytest_given import case, scenario, then

    @scenario(t'Brew {case.cup_size} ml')

    def test_brew():
        with then('it brews'):
            pass
    ```

- **cup, does not match any parametrize column (have: \['cup'\])** — suite:
    ```
    import pytest
    from pytest_given import case, scenario, then

    @scenario(t'Brew {case.cup_size} ml')
    @pytest.mark.parametrize('cup', [200])
    def test_brew(cup):
        with then('it brews'):
            pass
    ```

## ✓ A parametrized value that closes a resource when it is deleted is not copied, so the test can still use it · 2 cases
`tests/integration/test_plugin.py::test_a_value_owning_a_resource_is_not_copied` · parametrization

- **given** a test over a fixture value with a connection {place}, which closes its descriptor when deleted
    - 📎 suite — *see parameter table*
- **when** the suite runs
- **then** the test passes, its connection still open

| place | suite |
|---|---|
| the value itself | suite |
| inside a dict | suite |

- **the value itself** — suite:
    ```
    import os
    import pytest
    from pytest_given import scenario, then

    class Connection:
        def __init__(self):
            self.descriptor = os.open(os.devnull, os.O_RDONLY)

        def __del__(self):
            os.close(self.descriptor)

    @pytest.fixture
    def shop(request):
        connection = Connection()
        return connection

    @scenario('Reading from the shop')
    @pytest.mark.parametrize('shop', ['a'], indirect=True)
    def test_read(shop):
        connection = shop['connection'] if isinstance(shop, dict) else shop
        with then('its connection is open'):
            assert os.fstat(connection.descriptor)
    ```

- **inside a dict** — suite:
    ```
    import os
    import pytest
    from pytest_given import scenario, then

    class Connection:
        def __init__(self):
            self.descriptor = os.open(os.devnull, os.O_RDONLY)

        def __del__(self):
            os.close(self.descriptor)

    @pytest.fixture
    def shop(request):
        connection = Connection()
        return {'name': 'shop', 'connection': connection}

    @scenario('Reading from the shop')
    @pytest.mark.parametrize('shop', ['a'], indirect=True)
    def test_read(shop):
        connection = shop['connection'] if isinstance(shop, dict) else shop
        with then('its connection is open'):
            assert os.fstat(connection.descriptor)
    ```

## ✓ A «scenario» that fails as expected keeps its steps, error and reason under its own status
`tests/integration/test_plugin.py::test_marked_expected_failure_is_xfailed`

- **given** a «scenario» marked xfail whose body fails
    - 📎 suite:
        ```
        import pytest
        from pytest_given import scenario, given, then

        @scenario("Planned")
        @pytest.mark.xfail(reason="not implemented yet")
        def test_planned():
            with given("a value"):
                value = 1
            with then("it is two"):
                assert value == 2
        ```
- **when** the suite runs with a JSON `--given-report`
- **then** pytest counts the test xfailed
- **then** the «report» marks the «scenario» xfailed with its reason, its steps and the error that broke it

## ✓ A rerun «scenario» is reported as its last attempt ran
`tests/integration/test_plugin.py::test_a_rerun_scenario_is_reported_as_its_last_attempt`

- **given** a «scenario» that fails its first attempt and passes the next
    - 📎 suite:
        ```
        from pytest_given import scenario, given, then

        attempts = []

        @scenario("Flaky")
        def test_flaky():
            attempts.append(1)
            with given(t"attempt {len(attempts)}"):
                pass
            with then("it passes on a rerun"):
                assert len(attempts) > 1
        ```
- **when** the suite runs with pytest-rerunfailures and a JSON `--given-report`
- **then** pytest counts one rerun and one pass
- **then** the «report» shows the «scenario» passed, with the steps of its second attempt

## ✓ A helper decorated with a lambda records a «step» per call, worded with that call's arguments
`tests/integration/test_plugin.py::test_a_helper_decorated_with_a_lambda_words_each_call` · spec/lambda-text

- **given** a «scenario» that calls a helper twice, whose `@when` takes a lambda over `coins`
    - 📎 suite:
        ```
        from pytest_given import scenario, then, when

        @when(lambda coins: t'I insert ${sum(coins)}')
        def insert(coins):
            return sum(coins)

        @scenario('Paying in two steps')
        def test_buy():
            paid = insert([1, 1]) + insert([2, 1])
            with then('the coffee is paid'):
                assert paid == 5
        ```
- **when** the suite runs with a JSON `--given-report`
- **then** the «scenario» has a when «step» for each call
- **then** each step reads the sum of the coins of its call, recorded as a value

## ✓ A lambda parameter that is not one of its helper or test is refused · 2 cases
`tests/integration/test_plugin.py::test_a_lambda_parameter_naming_nothing_is_refused` · spec/lambda-text, validation

- **given** a lambda in {place}, whose parameter misspells `guest` as `gest`
    - 📎 suite — *see parameter table*
- **when** the suite runs with a JSON `--given-report`
- **then** the error names `gest`, and `guest` as the parameter {function} does have
- **then** no test passes
- **then** no «report» is written

| place | suite | function |
|---|---|---|
| a helper's decorator | suite | book |
| a given annotation | suite | test_book |

- **a helper's decorator, book** — suite:
    ```
    from pytest_given import scenario, then, when

    @when(lambda gest: t'{gest} books a room')
    def book(guest):
        return guest

    @scenario('Booking a room')
    def test_book():
        booked = book('Ada')
        with then('it is booked'):
            assert booked
    ```

- **a given annotation, test_book** — suite:
    ```
    from typing import Annotated
    import pytest
    from pytest_given import given, scenario, then

    @scenario('Booking a room')
    @pytest.mark.parametrize('guest', ['Ada'])
    def test_book(guest: Annotated[str, given(lambda gest: t'a guest {gest}')]):
        with then('it is booked'):
            assert guest
    ```

## ✓ The «report» stores a definition as written, each «definition ref» a «term ref» part
`tests/integration/test_plugin.py::test_the_report_stores_a_definition_as_written_with_its_refs_as_parts` · spec/definition-refs

- **given** a «glossary» declared in code whose Guest definition bolds Room, a «term» declared after it
    - 📎 conftest:
        ```
        from pytest_given import Glossary

        g = Glossary()
        guest = g.actor('Guest', 'Books a **Room** for a stay.')
        room = g.work_object('Room')
        ```
- **when** the suite runs with a JSON `--given-report`
    - 📎 definition:
        ```
        {
          "text": "Books a **Room** for a stay.",
          "parts": [
            {
              "value": "Books a "
            },
            {
              "term_id": "room",
              "display": "Room"
            },
            {
              "value": " for a stay."
            }
          ]
        }
        ```
- **then** the definition's text is as written, bold included
- **then** its parts hold the «definition ref» as a «term ref» to Room

## ✓ An editor «source link» opens the file under the rootdir, wherever pytest runs from
`tests/integration/test_plugin.py::test_editor_source_link_resolves_against_the_rootdir`

- **given** a suite whose test sits in a subdirectory, run from inside it
- **when** the HTML report renders with the vscode preset
- **then** the link names the test file's path from the rootdir

## ✓ A «scenario» is matched against each of its «stories»
`tests/integration/test_plugin.py::test_scenario_matched_against_two_stories`

- **given** a «scenario» binding two «stories» whose «sentence» its «narration» fits
    - 📎 suite:
        ```
        from pytest_given import Glossary, scenario, sentence, story, when

        g = Glossary()
        guest = g.actor('Guest')
        search = g.activity('search')
        room = g.work_object('Room')
        a = story('Book', [sentence(guest, search, room)])
        b = story('Stay', [sentence(guest, search, room)])

        @scenario('both', stories=[a, b])
        def test_both():
            with when(t'the {guest} does a {search} for a {room}'):
                pass
        ```
- **when** the suite runs with a JSON `--given-report`
- **then** the test passes
- **then** the «scenario» binds both «stories» and covers the «sentence» of each

## ✓ A declared «story» appears in the report even when no «scenario» covers it
`tests/integration/test_plugin.py::test_a_declared_story_no_scenario_covers_appears`

- **given** a suite declaring a «story» that no «scenario» names or «pins»
    - 📎 suite:
        ```
        from pytest_given import Glossary, given, scenario, sentence, story

        g = Glossary()
        guest = g.actor('Guest')
        search = g.activity('search')
        room = g.work_object('Room')
        story('Unread', [sentence(guest, search, room)])

        @scenario('x')
        def test_x():
            with given('something'):
                pass
        ```
- **when** the suite runs with a JSON `--given-report`
- **then** the report lists the «story», its «sentence» covered by nothing

## ✓ A pinned «scenario» still counts its «step» «pins»
`tests/integration/test_plugin.py::test_a_pinned_scenario_still_counts_its_step_pins`

- **given** a «scenario» pinning one «sentence», whose «steps» pin a second and narrate a third
    - 📎 suite:
        ```
        from pytest_given import Glossary, given, scenario, sentence, story

        g = Glossary()
        guest = g.actor('Guest')
        search = g.activity('search')
        room = g.work_object('Room')
        s = story('Book', [
            sentence(guest('Alice'), search, room),
            sentence(guest('Bob'), search, room),
            sentence(guest, search, room)])

        @scenario('x', stories=s, pins=s[1])
        def test_x():
            with given('a pinned step', pins=s[2]):
                pass
            with given(t'the {guest} does a {search} for a {room}'):
                pass
        ```
- **when** the suite runs with a JSON `--given-report`
- **then** the «scenario» covers both pinned «sentences» and not the one its narration would match

## ✓ A «step» «pin» into a «story» outside stories= covers it
`tests/integration/test_plugin.py::test_a_step_pin_into_a_story_outside_stories_covers_it`

- **given** a «step» pinning a «story» its «scenario» does not name
    - 📎 suite:
        ```
        from pytest_given import Glossary, given, scenario, sentence, story

        g = Glossary()
        guest = g.actor('Guest')
        search = g.activity('search')
        room = g.work_object('Room')
        a = story('Book', [sentence(guest, search, room)])
        b = story('Stay', [sentence(guest, search, room)])

        @scenario('x', stories=a)
        def test_x():
            with given('thing', pins=b[1]):
                pass
        ```
- **when** the suite runs with a JSON `--given-report`
- **then** the «scenario» passes and covers the pinned «sentence», in the «story» it did not name

## ✓ A wide «fixture recording» keeps its «pins» in every «scenario» it is grafted into
`tests/integration/test_plugin.py::test_a_wide_fixture_pin_counts_in_every_scenario_it_reaches`

- **given** a module-scoped «step fixture» pinning a «sentence», set up first by an unannotated test
    - 📎 suite:
        ```
        import pytest
        from pytest_given import Glossary, given, scenario, sentence, story

        g = Glossary()
        guest = g.actor('Guest')
        search = g.activity('search')
        room = g.work_object('Room')
        a = story('Book', [sentence(guest, search, room)])
        b = story('Stay', [sentence(guest, search, room)])

        @pytest.fixture(scope='module')
        @given('a module-scoped arrangement')
        def wide():
            with given('an inner step', pins=a[1]):
                pass
            yield 1

        def test_unannotated(wide):
            assert wide == 1

        @scenario('first', stories=a)
        def test_first(wide):
            pass

        @scenario('second', stories=b)
        def test_second(wide):
            pass
        ```
- **when** the suite runs with a JSON `--given-report`
- **then** every test passes, and both «scenarios» cover the pinned «sentence», whichever «story» they name

## ✓ A «given annotation»'s «pin» lands on the «step» it adds
`tests/integration/test_plugin.py::test_a_pin_on_a_given_annotation_pins_its_step`

- **given** a «scenario» whose «given annotation» on a «plain fixture» carries a «pin»
    - 📎 suite:
        ```
        from typing import Annotated
        import pytest
        from pytest_given import Glossary, given, scenario, sentence, story

        g = Glossary()
        guest = g.actor('Guest')
        search = g.activity('search')
        room = g.work_object('Room')
        s = story('Book', [sentence(guest, search, room)])

        @pytest.fixture
        def room_number():
            return 7

        @scenario('x', stories=s)
        def test_x(room_number: Annotated[int, given('a room', pins=s[1])]):
            pass
        ```
- **when** the suite runs
- **then** the annotation's «step» carries the «pin»

## ✓ A «given annotation» retells the «pins» of the «step fixture» label it replaces · 3 cases
`tests/integration/test_plugin.py::test_a_given_annotation_retells_the_step_fixture_pins`

- **given** a «story» `a`, and a «given annotation» with pins={annotation_pins} over a «step fixture» pinning a\[1\]
    - 📎 suite — *see parameter table*
- **when** the suite runs
- **then** the grafted root pins the sentences {root_sentences} of `a`
- **then** the inner «step» keeps its own «pin», a\[3\]

| case ID | annotation_pins | suite | root_sentences |
|---|---|---|---|
| none-keeps | None | suite | \[1\] |
| empty-clears | \[\] | suite | \[\] |
| list-replaces | \[a\[2\]\] | suite | \[2\] |

- **none-keeps** — suite:
    ```
    from typing import Annotated
    import pytest
    from pytest_given import Glossary, given, scenario, sentence, story

    g = Glossary()
    guest = g.actor('Guest')
    search = g.activity('search')
    room = g.work_object('Room')
    a = story('Book', [
        sentence(guest, search, room),
        sentence(guest('Alice'), search, room),
        sentence(guest('Bob'), search, room)])

    @pytest.fixture
    @given('a fixture label', pins=a[1])
    def arranged():
        with given('an inner step', pins=a[3]):
            pass
        return 1

    @scenario('x', stories=a)
    def test_x(
        arranged: Annotated[
            int, given('a retold label', pins=None)
        ],
    ):
        pass
    ```

- **empty-clears** — suite:
    ```
    from typing import Annotated
    import pytest
    from pytest_given import Glossary, given, scenario, sentence, story

    g = Glossary()
    guest = g.actor('Guest')
    search = g.activity('search')
    room = g.work_object('Room')
    a = story('Book', [
        sentence(guest, search, room),
        sentence(guest('Alice'), search, room),
        sentence(guest('Bob'), search, room)])

    @pytest.fixture
    @given('a fixture label', pins=a[1])
    def arranged():
        with given('an inner step', pins=a[3]):
            pass
        return 1

    @scenario('x', stories=a)
    def test_x(
        arranged: Annotated[
            int, given('a retold label', pins=[])
        ],
    ):
        pass
    ```

- **list-replaces** — suite:
    ```
    from typing import Annotated
    import pytest
    from pytest_given import Glossary, given, scenario, sentence, story

    g = Glossary()
    guest = g.actor('Guest')
    search = g.activity('search')
    room = g.work_object('Room')
    a = story('Book', [
        sentence(guest, search, room),
        sentence(guest('Alice'), search, room),
        sentence(guest('Bob'), search, room)])

    @pytest.fixture
    @given('a fixture label', pins=a[1])
    def arranged():
        with given('an inner step', pins=a[3]):
            pass
        return 1

    @scenario('x', stories=a)
    def test_x(
        arranged: Annotated[
            int, given('a retold label', pins=[a[2]])
        ],
    ):
        pass
    ```

## ✓ A plugin registered from a conftest warns instead of degrading silently
`tests/integration/test_plugin.py::test_a_conftest_registered_plugin_warns_instead_of_degrading_silently` · validation

- **given** a «scenario» and a conftest that registers the plugin
- **when** the suite runs with plugin autoload disabled
- **then** the run passes and the report is still written
- **then** the «scenario» keeps its rootdir-relative source
- **then** pytest's warnings summary says it loaded too late to prepare capture

## ✓ A «glossary» declared in a test module reaches the «report» without a «story»
`tests/integration/test_plugin.py::test_glossary_in_a_test_module_is_discovered_without_a_story`

- **given** a test module that declares a «glossary», with no «story» and no conftest
    - 📎 test_module.py:
        ```
        from pytest_given import Glossary, scenario, when

        g = Glossary()
        guest = g.actor('Guest')


        @scenario('A guest arrives')
        def test_guest_arrives():
            with when(t'the {guest} arrives'):
                pass
        ```
- **when** the suite runs with a JSON `--given-report`
- **then** the «report» carries the «glossary»

## ✓ A «glossary» a test constructs while it runs is not the suite's «glossary»
`tests/integration/test_plugin.py::test_a_glossary_constructed_in_a_test_does_not_count`

- **given** a test module with a «glossary», whose test constructs another one
    - 📎 test_module.py:
        ```
        from pytest_given import Glossary, scenario

        g = Glossary()
        g.actor('Guest')


        @scenario('x')
        def test_x():
            Glossary().actor('Host')
        ```
- **when** the suite runs with a JSON `--given-report`
- **then** the «report» carries the module's «glossary»

## ✓ A suite's modules may construct only one «glossary»
`tests/integration/test_plugin.py::test_two_glossaries_raise_naming_where_each_was_constructed` · validation

- **given** a conftest and a test module that each construct a «glossary»
    - 📎 conftest.py:
        ```
        from pytest_given import Glossary

        g1 = Glossary()
        ```
    - 📎 test_module.py:
        ```
        from pytest_given import Glossary, scenario

        g2 = Glossary()


        @scenario('x')
        def test_x():
            pass
        ```
- **when** the suite runs with a JSON `--given-report`
- **then** the run fails without a «report», naming where each «glossary» was constructed

## ✓ A «given annotation» whose t-string names its own parameter is refused, since only a lambda can read it
`tests/integration/test_plugin.py::test_a_tstring_given_annotation_cannot_read_its_parameter` · spec/lambda-text, validation

- **given** a «parametrized scenario» with a «given annotation» on `size`, whose t-string holds `size`
    - 📎 suite:
        ```
        from typing import Annotated
        import pytest
        from pytest_given import given, scenario, then

        @scenario('Ordering a cup')
        @pytest.mark.parametrize('size', [200])
        def test_order(size: Annotated[int, given(t'an order for {size} ml')]):
            with then('it is taken'):
                assert size
        ```
- **when** the suite runs with a JSON `--given-report`
- **then** the test errors, naming the parameter and the lambda to write
- **then** no «report» is written

## ✓ A «given annotation» is narrated even when a type in the signature cannot be resolved
`tests/integration/test_plugin.py::test_a_given_annotation_survives_a_type_only_import`

- **given** a «scenario» with a «given annotation» on two parameters, one of them typed with a class imported under `TYPE_CHECKING`
    - 📎 suite:
        ```
        from typing import TYPE_CHECKING, Annotated
        import pytest
        from pytest_given import given, scenario, then

        if TYPE_CHECKING:
            from shop import Shop

        @pytest.fixture
        def shop():
            return 'shop'

        @scenario('Ordering a cup')
        @pytest.mark.parametrize('size', [200])
        def test_order(
            shop: Annotated[Shop, given('an open shop')],
            size: Annotated[int, given(lambda size: t'an order for {size} ml')],
        ):
            with then('it is taken'):
                assert shop
        ```
- **when** the suite runs with a JSON `--given-report`
- **then** both given «steps» are in the «report»

## ✓ A «given annotation» written as a lambda reads any argument of the test
`tests/integration/test_plugin.py::test_a_lambda_given_annotation_reads_any_argument_of_the_test` · spec/lambda-text

- **given** a «parametrized scenario» with a «given annotation» on a «plain fixture», whose lambda also takes the parametrized `nights`
    - 📎 suite:
        ```
        from typing import Annotated
        import pytest
        from pytest_given import Glossary, given, scenario, then

        g = Glossary()
        g.work_object("Room")

        @pytest.fixture
        def room():
            return {"number": 101}

        @scenario("Booking a room")
        @pytest.mark.parametrize("nights", [1, 2])
        def test_book(
            nights,
            room: Annotated[
                dict,
                given(lambda room, nights:
                    t'{g["room"]} {room["number"]} is free for {nights} nights'),
            ],
        ):
            with then("it is booked"):
                assert room
        ```
- **when** the suite runs with a JSON `--given-report`
- **then** the given «step» reads the fixture value and points `nights` at its column
- **then** it holds the «term ref»

## ✓ A lambda takes the parameters its text needs, by name
`tests/integration/test_plugin.py::test_a_lambda_takes_the_parameters_its_text_needs_by_name` · spec/lambda-text

- **given** a helper whose lambda leaves out one parameter and swaps the others
    - 📎 helper:
        ```
        @when(lambda nights, guest: t'{guest} books {nights} nights')
        def book(guest, room, nights):
            return f'{guest}, {room}, {nights}'
        ```
- **given** a test that calls it, whose «given annotation» takes one of two parametrized values
    - 📎 test:
        ```
        @scenario('Booking a room')
        @pytest.mark.parametrize(('room', 'floor'), [('suite', 3)])
        def test_book(
            room,
            floor: Annotated[int, given(lambda floor: t'a room on floor {floor}')],
        ):
            booking = book('Ada', room, 2)
            with then('it is booked'):
                assert booking == 'Ada, suite, 2'
        ```
- **when** the suite runs with a JSON `--given-report`
- **then** the «step» of the helper reads "Ada books 2 nights"
- **then** the «given annotation» points at the column it names

## ✓ A «case» whose setup stopped early does not keep the others from being reported
`tests/integration/test_plugin.py::test_a_case_that_stopped_before_a_step_fixture_does_not_cost_the_report` · parametrization

- **given** a «parametrized scenario» whose second «case» fails in a «plain fixture», before its «step fixture» runs
    - 📎 suite:
        ```
        from typing import Annotated

        @pytest.fixture
        def payment(n):
            if n == 2:
                raise ValueError('no')

        @pytest.fixture
        @given('a till')
        def till(payment):
            pass

        @scenario('Paying')
        @pytest.mark.parametrize('n', [1, 2])
        def test_it(payment, till, n: Annotated[int, given('some coins')]):
            with then('it is paid'):
                pass
        ```
- **when** the suite runs with a JSON `--given-report`
- **then** the «scenario» has every «step» of the first «case»
- **then** its «parameter table» shows the second «case» as an error

## ✓ A bare run writes no «report» at all
`tests/integration/test_plugin.py::test_no_output_flags_writes_nothing`

- **given** a suite with one «scenario»
    - 📎 suite:
        ```

            import pytest
            from pytest_given import scenario, given, when, then

            @scenario('Buy coffee')
            def test_buy():
                with given('a machine'):
                    pass
                with when('I insert money'):
                    pass
                with then('I get coffee'):
                    assert True
        ```
- **when** the suite runs with no output flag
- **then** the run passes
- **then** no report file is written, and no narration is printed

## ✓ `--given-report -` prints the «narration» to stdout
`tests/integration/test_plugin.py::test_a_dash_prints_a_fenced_block`

- **given** a suite with one «scenario»
- **when** the suite runs with `--given-report -`
- **then** the narration is printed between the fence markers

## ✓ A «report» is not written over by a run that runs no tests · 3 cases
`tests/integration/test_plugin.py::test_a_run_that_runs_no_tests_leaves_the_previous_report_untouched` · validation

- **given** a suite with one «scenario» and its written «report»
- **when** the suite runs again with {mode}
- **then** the run passes
- **then** the report on disk is still the one the real run wrote
- **then** the summary says no report was written, because {reason}

| mode | reason |
|---|---|
| --collect-only | a --collect-only run runs no tests |
| --setup-only | a --setup-only run stops before the tests |
| --setup-plan | a --setup-plan run plans setup but runs no tests |

## ✓ The Markdown «report» leaves the line out of each «scenario» anchor under `given_md_lines = false`
`tests/integration/test_plugin.py::test_given_md_lines_ini_drops_the_anchor_line`

- **given** a suite with one «scenario», and `given_md_lines = false`
- **when** the suite runs with a Markdown `--given-report`
- **then** the anchor is the node ID, without a line number

## ✓ `--given-md-source` ends each «scenario» of the Markdown «report» with its test function, under its line numbers
`tests/integration/test_plugin.py::test_given_md_source_shows_the_test_function`

- **given** a suite with one «scenario»
- **when** the suite runs with a Markdown `--given-report` and `--given-md-source`
- **then** the «narration» is followed by the test function, decorator included, each line numbered as in the file
    - 📎 Rendered Markdown:
        ````
        # test_given_md_source_shows_the_test_function0

        ## ✓ Buy coffee
        `test_given_md_source_shows_the_test_function.py:4::test_buy`

        - **given** a machine
        - **when** I insert money
        - **then** I get coffee

        ```python
         4  @scenario('Buy coffee')
         5  def test_buy():
         6      with given('a machine'):
         7          pass
         8      with when('I insert money'):
         9          pass
        10      with then('I get coffee'):
        11          assert True
        ```
        ````

## ✓ Each `--given-report` path writes the format its suffix names
`tests/integration/test_plugin.py::test_each_report_path_writes_the_format_of_its_suffix`

- **given** a suite with one «scenario»
- **when** the suite runs with a `.json`, an `.html` and an `.md` path
- **then** the JSON file holds the «report» data
- **then** the HTML file holds a page
- **then** the Markdown file holds the narration

## ✓ An HTML path alone writes no JSON «report»
`tests/integration/test_plugin.py::test_an_html_path_alone_writes_no_json`

- **given** a suite with one «scenario»
- **when** the suite runs with an HTML `--given-report` alone
- **then** the HTML rendering is the only report file written

## ✓ A `--given-report` path naming a source file is refused before the suite runs
`tests/integration/test_plugin.py::test_a_sink_path_that_is_not_a_report_file_is_refused` · validation

- **given** a suite with one «scenario»
- **when** the suite runs with `--given-report` naming the test file
- **then** the run is refused, naming the path and the suffixes it takes
- **then** no test ran
- **then** the source file is left exactly as it was, not overwritten

## ✓ A rejected authoring form fails the run and writes no «report»
`tests/integration/test_plugin.py::test_a_rejected_form_fails_the_run_and_writes_no_sink` · parametrization, validation

- **given** a suite whose narration varies across parametrize cases
    - 📎 suite:
        ```

        import pytest
        from pytest_given import scenario, when

        @pytest.mark.parametrize('cup_size', [200, 350])
        @scenario('Brew')
        def test_brew(cup_size):
            with when(f'the machine brews {cup_size} ml'):
                pass
        ```
- **when** the suite runs with all three output flags
- **then** the run fails, naming the offending form
- **then** not one report file is written, and no traceback escapes

## ✓ `--given-title` names the «report» instead of the rootdir
`tests/integration/test_plugin.py::test_given_title_cli_flag_names_the_report`

- **given** a suite with one «scenario»
- **when** the suite runs with `--given-title`
- **then** the test passes
- **then** the title reaches the JSON metadata
- **then** the title also heads the Markdown rendering

## ✓ `--given-theme` sets the theme the HTML «report» opens in
`tests/integration/test_plugin.py::test_given_theme_cli_flag_sets_the_report_default`

- **given** a suite with one «scenario»
- **when** the suite runs with `--given-theme=dark`
- **then** the test passes
- **then** the page declares dark as its default theme

## ✓ A Markdown «report» printed to stdout is UTF-8, whatever the console's code page
`tests/integration/test_plugin.py::test_md_on_stdout_is_utf8_on_a_codepage_console`

- **given** a suite that passes
- **given** a console whose code page is cp1252, which has no status glyphs
- **when** the suite runs with `--given-report -`, in its own process
- **then** the scenario heading carries its ✓ glyph, not an escape

## ✓ An unknown theme stops the run before it collects
`tests/integration/test_plugin.py::test_an_unknown_theme_fails_before_the_suite_runs` · validation

- **given** a suite that would otherwise pass
- **when** the suite runs with a misspelled theme, and no HTML report
- **then** the run ends as a usage error, naming the flag the user typed
- **then** no test ran

## ✓ A «parametrized scenario» can decline the «grouping» and keep one «scenario» per «case»
`tests/integration/test_plugin.py::test_group_parametrized_false_emits_one_scenario_per_case` · parametrization

- **given** a «parametrized scenario» over two «cases» that declines the «grouping»
    - 📎 suite:
        ```
        import pytest
        from pytest_given import case, scenario, then

        @scenario(t'Brew {case.cup_size} ml', group_parametrized=False)
        @pytest.mark.parametrize('cup_size', [200, 300])
        def test_brew(cup_size):
            with then('it brews'):
                assert cup_size
        ```
- **when** the suite runs with a JSON `--given-report`
- **then** both cases pass
- **then** each «case» is its own «scenario», titled as authored and naming its «case ID» and «node ID», with no «parameter table»

## ✓ A run that writes no «report» still enforces the «grouping» rules
`tests/integration/test_plugin.py::test_bare_run_still_enforces_the_grouping_rules` · parametrization, validation

- **given** a suite whose f-string narration records no parts
    - 📎 suite:
        ```
        import pytest
        from pytest_given import scenario, then

        @scenario("Brew")
        @pytest.mark.parametrize('cup_size', [200, 300])
        def test_brew(cup_size):
            with then(f'it brews {cup_size} ml'):
                assert cup_size
        ```
- **when** the suite runs with no output flag
- **then** the run still fails, naming the offending form

## ✓ Every «scenario» carries the `pytest_given` marker
`tests/integration/test_plugin.py::test_the_marker_selects_the_scenarios_alone`

- **given** a suite with a «scenario», a «parametrized scenario» and a plain test
    - 📎 suite:
        ```
        import pytest
        from pytest_given import scenario, then

        @scenario("Brew")
        def test_brew():
            with then("it brews"):
                assert True

        @scenario("Pour")
        @pytest.mark.parametrize('cup_size', [200, 350])
        def test_pour(cup_size):
            with then(t"it pours {cup_size} ml"):
                assert cup_size

        def test_plain():
            assert True
        ```
- **when** the suite runs with -m pytest_given
- **then** the «scenario» and every «case» run
- **then** the plain test is deselected

## ✓ «Boolean phrases» word a Boolean in the «step», and the «parameter table» keeps the Boolean
`tests/integration/test_plugin.py::test_a_boolean_column_reads_as_phrases_in_the_step` · spec/boolean-phrases

- **given** a «parametrized scenario» narrating a Boolean with phrases
    - 📎 suite:
        ```
        import pytest
        from pytest_given import given, scenario

        @scenario('Pinning')
        @pytest.mark.parametrize('pinned', [False, True])
        def test_pin(pinned):
            with given(t'a step that {pinned:pins it|does not pin it}'):
                assert pinned in (False, True)
        ```
- **when** the suite runs with a Markdown `--given-report`
    - 📎 report:
        ```
        # test_a_boolean_column_reads_as_phrases_in_the_step0

        ## ✓ Pinning · 2 cases
        `test_a_boolean_column_reads_as_phrases_in_the_step.py:4::test_pin`

        - **given** a step that {pins it / does not pin it}

        | pinned |
        |---|
        | false |
        | true |
        ```
- **then** both «cases» pass
- **then** the «step» shows both phrases
- **then** the «parameter table» shows the Booleans

## ✓ A t-string «boolean phrase» over a value that is not a Boolean fails that «case», and no «report» is written
`tests/integration/test_plugin.py::test_a_phrase_spec_on_a_non_boolean_value_fails_the_case` · spec/boolean-phrases, validation

- **given** a t-string «step» with phrases, and a «case» of `None`
    - 📎 suite:
        ```
        import pytest
        from pytest_given import given, scenario

        @scenario('Pinning')
        @pytest.mark.parametrize('pinned', [True, None])
        def test_pin(pinned):
            with given(t'a step that {pinned:pins it|does not pin it}'):
                assert pinned in (True, None)
        ```
- **when** the suite runs with a Markdown `--given-report`
- **then** that «case» fails and the other passes
- **then** the failure names the spec and the type of the value
- **then** no «report» is written

## ✓ A «boolean phrase» in a «scenario title», over a value that is not a Boolean, fails the run
`tests/integration/test_plugin.py::test_a_title_phrase_spec_on_a_non_boolean_value_fails_the_run` · spec/boolean-phrases, validation

- **given** a «scenario title» with phrases, over a passing `None`
    - 📎 suite:
        ```
        import pytest
        from pytest_given import case, given, scenario

        @scenario(t'A step that {case.pinned:pins it|does not pin it}')
        @pytest.mark.parametrize('pinned', [True, None])
        def test_pin(pinned):
            with given('a step'):
                assert pinned in (True, None)
        ```
- **when** the suite runs with a Markdown `--given-report`
- **then** the run names the slot, the test and the type of the value
- **then** no «report» is written

## ✓ Two «cases» sharing a «case ID» in one «parameter table» are refused
`tests/integration/test_plugin.py::test_a_hidden_and_an_empty_case_id_in_one_table_are_refused` · parametrization, validation

- **given** a parametrize with a hidden «case» and one whose id is empty, both «case IDs» empty
- **when** the suite runs
- **then** the «grouping» is refused, naming both «node IDs» and the fixes

## ✓ A «markdown glossary»'s «uncategorized» «terms» reach the «report» with the kinds the run infers
`tests/integration/test_plugin_file_glossary.py::test_file_glossary_kinds_resolved_in_report`

- **given** a «markdown glossary» of «uncategorized» «terms» and a «story» whose «sentence» uses them
    - 📎 GLOSSARY.md:
        ```
        # Glossary

        | Term | Meaning |
        |------|---------|
        | Guest  | A person booking. |
        | Room   | A bookable room. |
        | search | Look up options. |
        ```
    - 📎 test_file.py:
        ```
        from pytest_given import scenario, when, story, sentence
        from conftest import g

        book = story('Book a room', [sentence(g['Guest'], g['search'], g['Room'])])


        @scenario('Guest searches', stories=book)
        def test_guest_searches():
            with when(t'{g["Guest"]} {g["search"]("searches for")} a {g["Room"]}'):
                pass
        ```
- **when** the suite runs with a JSON `--given-report`
- **then** the scenario passes
- **then** each «term» in the «report» takes the kind of its «slot»: actor, activity, object

## ✓ A saved «report» re-renders with each «term»'s «glossary section» and «avoided words»
`tests/integration/test_plugin_file_glossary.py::test_saved_json_rerenders_sections_and_avoid` · spec/glossary-sections

- **given** a suite whose code «glossary» sorts «terms» into two «glossary sections» and gives one «avoided words»
    - 📎 conftest.py:
        ```
        from pytest_given import Glossary

        g = Glossary()
        people = g.section('People')
        places = g.section('Places')
        guest = people.actor('Guest', avoid=['Customer (too broad)', '**Client**'])
        room = places.work_object('Room')
        ```
- **when** it runs with a JSON `--given-report` and the «report» is re-rendered
- **then** the run passes and the re-render succeeds
- **then** the «glossary» view groups the «terms» by «glossary section»
- **then** the «avoided words» survive, note included
- **then** the page data carries each «avoided word» as a plain word

## ✓ An image «attachment» lands in a folder beside each «report» file, which names it by path and hash
`tests/integration/test_plugin_images.py::test_an_attached_image_is_stored_beside_each_report_file` · spec/image-attachments

- **given** a «step» that attaches the bytes of a PNG screenshot
- **when** the suite writes its JSON, HTML and Markdown reports
- **then** the run passes
- **then** each file has an .attachments folder of its own holding the image
- **then** the JSON names the image by its relative path, format and sha256
- **then** the HTML shows the image and the Markdown links it

## ✓ With `--given-embed-attachments`, the HTML holds its images and travels as one file
`tests/integration/test_plugin_images.py::test_embedded_images_leave_the_html_one_file` · spec/image-attachments

- **given** a «step» that attaches the bytes of a PNG screenshot
- **when** the suite writes its JSON and HTML with `--given-embed-attachments`
- **then** the run passes
- **then** the HTML has the image as a data URI, and no folder
- **then** the JSON keeps its folder

## ✓ Markdown printed to stdout names an image, having no folder to link into
`tests/integration/test_plugin_images.py::test_markdown_on_stdout_names_an_image` · spec/image-attachments

- **given** a «step» that attaches the bytes of a PNG screenshot
- **when** the suite runs with `--given-report -`
- **then** the image shows as `[image: Screenshot, image/png]`

## ✓ A test that attaches `bytes` or a path that is no image, or not of the format it names, fails the run, and the message says what to pass · 3 cases
`tests/integration/test_plugin_images.py::test_what_is_no_image_fails_the_run` · validation, spec/image-attachments

- **given** a test that calls attach with the label Screenshot and {content}
- **when** the suite runs with a JSON `--given-report`
- **then** the run fails and writes no report
- **then** the message suggests {remedy}

| case ID | content | remedy |
|---|---|---|
| unknown bytes | b'%PDF-1.7' | content_type='image/svg+xml' |
| a text file | Path('app.log') | attach(label, path.read_text()) |
| another format | b'\\x89PNG\\r\\n\\x1a\\n one', content_type='image/jpeg' | leave content_type= out |

## ✓ «Narration lint» is off unless it is asked for
`tests/integration/test_plugin_lint.py::test_disabled_by_default_records_no_sources_and_reports_nothing`

- **given** a suite with one flawed «step»
    - 📎 suite:
        ```

        from pytest_given import scenario, given, when, then

        @scenario("Empty given")
        def test_empty_given():
            with given("a value"):
                pass
            with when("computing"):
                x = 2
            with then("it is two"):
                assert x == 2
        ```
- **when** the suite runs without the lint flag
- **then** the run passes and says nothing about the lint
- **then** no step source is recorded, so the AST surface costs nothing

## ✓ An error-«severity» «lint finding» fails the run
`tests/integration/test_plugin_lint.py::test_enabled_error_finding_fails_the_run`

- **given** a suite whose given «step» has an empty body
    - 📎 suite:
        ```

        from pytest_given import scenario, given, when, then

        @scenario("Empty given")
        def test_empty_given():
            with given("a value"):
                pass
            with when("computing"):
                x = 2
            with then("it is two"):
                assert x == 2
        ```
- **when** the suite runs with the lint enabled
- **then** the run exits failed, naming the «lint rule» and the step

## ✓ A «narration lint» run that finds nothing says so
`tests/integration/test_plugin_lint.py::test_enabled_clean_suite_exits_zero_and_captures_sources`

- **given** a suite whose «steps» are all sound
    - 📎 suite:
        ```

        from pytest_given import scenario, given, when, then

        @scenario("Clean")
        def test_clean():
            with given("a value"):
                x = 1
            with when("it is doubled"):
                x = x * 2
            with then("it is two"):
                assert x == 2
        ```
- **when** the suite runs with the lint enabled
- **then** the run passes
- **then** the summary says the lint ran and found nothing
- **then** every «step» source is recorded for the AST rules

## ✓ A «lint rule» downgraded to warn reports without failing the run
`tests/integration/test_plugin_lint.py::test_warn_override_prints_but_does_not_fail`

- **given** a suite whose given «step» has an empty body
    - 📎 suite:
        ```

        from pytest_given import scenario, given, when, then

        @scenario("Empty given")
        def test_empty_given():
            with given("a value"):
                pass
            with when("computing"):
                x = 2
            with then("it is two"):
                assert x == 2
        ```
- **when** the suite runs with that «lint rule» set to warn
- **then** the run still passes
- **then** the «lint finding» is printed anyway

## ✓ An ignore entry suppresses the «lint findings» it matches, and one that matches nothing fails the run · 4 cases
`tests/integration/test_plugin_lint.py::test_an_ignore_entry_suppresses_what_it_matches` · validation

- **given** a suite with {suite}
    - 📎 test file — *see parameter table*
- **when** the suite runs with the lint and given_lint_ignore={entry}
- **then** the lint outcome is {outcome}, and only a suppressed run passes
- **then** an unsuppressed «lint finding» is reported as an error
- **then** an entry that suppressed nothing is reported as stale

| suite | test file | entry | outcome |
|---|---|---|---|
| a flawed step | test file | '' | reported |
| a flawed step | test file | '\*::test_empty_given' | suppressed |
| a flawed step | test file | 'empty-step: \*::test_empty_given' | suppressed |
| a clean step | test file | '\*::test_nothing' | stale |

- **a flawed step, '', reported** — test file:
    ```

    from pytest_given import scenario, given, when, then

    @scenario("Empty given")
    def test_empty_given():
        with given("a value"):
            pass
        with when("computing"):
            x = 2
        with then("it is two"):
            assert x == 2
    ```

- **a flawed step, '\*::test_empty_given', suppressed** — test file:
    ```

    from pytest_given import scenario, given, when, then

    @scenario("Empty given")
    def test_empty_given():
        with given("a value"):
            pass
        with when("computing"):
            x = 2
        with then("it is two"):
            assert x == 2
    ```

- **a flawed step, 'empty-step: \*::test_empty_given', suppressed** — test file:
    ```

    from pytest_given import scenario, given, when, then

    @scenario("Empty given")
    def test_empty_given():
        with given("a value"):
            pass
        with when("computing"):
            x = 2
        with then("it is two"):
            assert x == 2
    ```

- **a clean step, '\*::test_nothing', stale** — test file:
    ```

    from pytest_given import scenario, given, when, then

    @scenario("Clean")
    def test_clean():
        with given("a value"):
            x = 1
        with when("it is doubled"):
            x = x * 2
        with then("it is two"):
            assert x == 2
    ```

## ✓ Either «narration lint» flag overrides the ini for one run
`tests/integration/test_plugin_lint.py::test_the_flag_overrides_the_ini_in_both_directions`

- **given** a suite with one flawed «step»
    - 📎 suite:
        ```

        from pytest_given import scenario, given, when, then

        @scenario("Empty given")
        def test_empty_given():
            with given("a value"):
                pass
            with when("computing"):
                x = 2
            with then("it is two"):
                assert x == 2
        ```
- **when** the suite runs with the lint enabled by ini but off by flag
- **then** the lint does not run
- **when** the suite runs with the lint disabled by ini but on by flag
- **then** the lint runs and its error finding fails the run

## ✓ An error «lint finding» leaves a more specific exit code alone
`tests/integration/test_plugin_lint.py::test_lint_error_does_not_mask_a_more_specific_exit_code`

- **given** a suite whose lint would fail, under a stale ignore entry
    - 📎 suite:
        ```

        from pytest_given import scenario, given, when, then

        @scenario("Empty given")
        def test_empty_given():
            with given("a value"):
                pass
            with when("computing"):
                x = 2
            with then("it is two"):
                assert x == 2
        ```
- **when** the suite runs deselected, so nothing is collected
- **then** the lint still reports the stale entry as an error «lint finding»
- **then** the run keeps NO_TESTS_COLLECTED rather than reporting a test failure

## ✓ A failure inside the lint keeps the «report» it was handed
`tests/integration/test_plugin_lint.py::test_a_lint_failure_is_reported_and_keeps_the_written_report` · validation

- **given** a clean suite and a lint pass that raises
- **when** the suite runs with an HTML report
- **then** the failure is summarized as the lint's, rather than raised as a traceback or titled as a report that was not written
- **then** the report that was already written is still there

## ✓ Under pytest-xdist, a «report» or the «narration lint» runs on --dist loadfile, which pytest-given picks when no --dist is given · 3 cases
`tests/integration/test_plugin_xdist.py::test_a_report_or_lint_under_xdist_runs_on_loadfile` · spec/xdist-reports

- **given** a suite that would otherwise pass
- **when** pytest starts with {args}
- **then** the run settles on --dist {dist}

| case ID | args | dist |
|---|---|---|
| bare | -n 2 --given-report=report.json | loadfile |
| loadfile | -n 2 --dist loadfile --given-lint | loadfile |
| neither | -n 2 --no-given-lint | load |

## ✓ Under pytest-xdist, a «report» or the «narration lint» stops before it collects when another --dist is chosen · 3 cases
`tests/integration/test_plugin_xdist.py::test_a_report_or_lint_under_another_dist_stops` · validation, spec/xdist-reports

- **given** a suite that would otherwise pass
- **when** the suite runs with {args}
- **then** it stops with a usage error, before any test runs

| case ID | args |
|---|---|
| load | -n 2 --dist load --given-report=report.json |
| worksteal | -n 2 --dist worksteal --given-lint |
| distload | -n 2 -d --given-report=report.json |

## ✓ Under pytest-xdist, the «report» and the «narration lint» see the same «scenario»s, «story»s and «glossary» as a serial run
`tests/integration/test_plugin_xdist.py::test_an_xdist_run_reports_and_lints_like_a_serial_one` · spec/xdist-reports

- **given** two test files, one declaring a story and its glossary
- **given** an ignore entry for test_a.py and an empty step in test_b.py
- **when** the suite runs with `--given-lint` without -n, and on 2 xdist workers
- **then** each file ran on a worker of its own
- **then** both reports hold the same scenarios, stories and glossary
- **then** both runs flag the empty step in test_b.py, and neither finds the ignore entry stale

## ✓ A «scenario» records under its «node ID»
`tests/unit/capture/test_collector.py::test_start_and_finish_scenario`

- **given** a fresh «collector»
- **when** a «scenario» starts under its «node ID» and finishes
- **then** it carries its «node ID», «scenario title», status and «tag»

## ✓ The «collector» records each «step» with its «phase»
`tests/unit/capture/test_collector.py::test_collect_steps`

- **given** an «active scenario» in a fresh «collector»
- **when** a given and a when «step» are pushed
- **then** each «step» carries its «phase»

## ✓ «Steps» pushed during fixture setup record into the «fixture recording»
`tests/unit/capture/test_collector.py::test_push_step_during_fixture_setup_records_into_recording`

- **given** a «fixture recording» under setup
- **when** a «step» is pushed inside the fixture body
- **then** it is recorded as a child of the recording root

## ✓ An «attachment» lands on the «step» being recorded
`tests/unit/capture/test_collector.py::test_attach_during_fixture_setup_records_into_recording`

- **given** a «fixture recording» under setup
- **when** an «attachment» is attached inside the fixture body
- **then** the «attachment» lands on the recording root

## ✓ Fixture-body «steps» do not leak into the «active scenario»
`tests/unit/capture/test_collector.py::test_push_step_routing_isolates_recording_from_scenario`

- **given** an «active scenario» with a «fixture recording»
- **when** a «step» is pushed inside the fixture body
- **then** the step lives only in the recording, not the scenario

## ✓ An «attachment» outside every «step» is refused
`tests/unit/capture/test_collector.py::test_attach_outside_any_step_raises` · validation

- **given** an «active scenario» with no «step» open
- **when** an «attachment» is made from the test body
- **then** it is refused rather than dropped

## ✓ Each «graft» gets its own copy of the «fixture recording»
`tests/unit/capture/test_collector.py::test_graft_recording_deep_copies_into_scenario`

- **given** a «fixture recording» with a nested child «step»
- **when** a «graft» copies it into the «active scenario»
- **then** the scenario gains a deep copy of the recorded steps

## ✓ A teardown failure keeps the error the «scenario» already carries
`tests/unit/capture/test_collector.py::test_fail_keeps_an_existing_error`

- **given** a «scenario» that already failed in its body
- **when** its fixture then also fails in teardown
- **then** the body failure is what the report shows

## ✓ A «collector» reports which «node IDs» it recorded
`tests/unit/capture/test_collector.py::test_records_reports_only_recorded_node_ids`

- **given** a «collector» that recorded one «scenario»
- **when** the recorded and an unrecorded node ID are both asked about
- **then** only the recorded node ID is claimed

## ✓ A «given annotation» with no recording behind it is «grafted» as a childless given «step»
`tests/unit/capture/test_collector.py::test_graft_given_annotation_appends_childless_given_step`

- **given** an «active scenario» is being recorded
- **when** a «given annotation» is «grafted» on its own
- **then** the step is a given with no children

## ✓ «Grafting» with a «given annotation» replaces the root label but keeps children
`tests/unit/capture/test_collector.py::test_graft_recording_override_replaces_root_narration_keeps_children`

- **given** a «fixture recording» whose root has a label and a child
- **when** the «graft» carries a «given annotation»
- **then** the grafted root shows the annotation's text and keeps its children

## ✓ «Grafting» with no «active scenario» is refused
`tests/unit/capture/test_collector.py::test_graft_given_annotation_without_scenario_is_refused` · validation

- **given** a collector with no «active scenario»
- **when** a leaf «graft» runs
- **then** the invariant is asserted rather than silently dropping the step

## ✓ A «definition ref» names its «term» by canonical name or «S-form», in any case
`tests/unit/capture/test_definition_refs.py::test_a_definition_ref_names_its_term_by_canonical_name_or_s_form` · spec/definition-refs

- **given** a «glossary» whose Step definition bolds "phase" and "Attachments"
- **when** its «definition refs» resolve at session finish
- **then** each bold span is a «term ref» to the «term» it names, in the words its author wrote

## ✓ A «markdown glossary» looks «terms» up case-insensitively
`tests/unit/capture/test_file_glossary.py::test_lookup_is_case_insensitive`

- **given** a «markdown glossary» loaded from a Markdown file
    - 📎 Glossary file:
        ```
        # Glossary

        | Term | Meaning |
        |------|---------|
        | Guest  | A person booking. |
        | Room   | A bookable room. |
        | search | Look up options. |
        ```
- **when** the same «term» is looked up in three different cases
- **then** every lookup resolves to one handle type and the same id

## ✓ A looked-up «term» reads as the lookup spells it when only case or hyphens differ · 6 cases
`tests/unit/capture/test_file_glossary.py::test_lookup_reads_as_spelled`

- **given** a «markdown glossary» loaded from a Markdown file
    - 📎 Glossary file:
        ```
        | Term | Meaning |
        |---|---|
        | Parameter table | One row per case. |
        | search | Look up options. |
        | when_then | An action and its outcome. |
        ```
- **when** a «term» is looked up as {spelling}
- **then** its handle reads {reading}

| spelling | reading |
|---|---|
| Parameter table | Parameter table |
| parameter table | parameter table |
| PARAMETER TABLE | PARAMETER TABLE |
| parameter-table | parameter-table |
| Search | Search |
| when then | when_then |

## ✓ Repeated lookups of one spelling return the same handle
`tests/unit/capture/test_file_glossary.py::test_handles_are_memoized`

- **given** a «markdown glossary» loaded from a Markdown file
    - 📎 Glossary file:
        ```
        # Glossary

        | Term | Meaning |
        |------|---------|
        | Guest  | A person booking. |
        | Room   | A bookable room. |
        | search | Look up options. |
        ```
- **when** the same «term» is looked up twice in one spelling
- **then** both lookups return the one memoized handle

## ✓ File-loaded «terms» start «uncategorized»
`tests/unit/capture/test_file_glossary.py::test_terms_start_uncategorized`

- **given** a Markdown glossary file with no kind column
    - 📎 Glossary file:
        ```
        # Glossary

        | Term | Meaning |
        |------|---------|
        | Guest  | A person booking. |
        | Room   | A bookable room. |
        | search | Look up options. |
        ```
- **when** a «markdown glossary» loads it
- **then** each «term» is «uncategorized» until «kind inference» runs

## ✓ A misspelt name looked up in a «markdown glossary» gets a spelling hint
`tests/unit/capture/test_file_glossary.py::test_unknown_name_raises_with_suggestion` · diagnostics, validation

- **given** a «markdown glossary» loaded from a Markdown file
    - 📎 Glossary file:
        ```
        # Glossary

        | Term | Meaning |
        |------|---------|
        | Guest  | A person booking. |
        | Room   | A bookable room. |
        | search | Look up options. |
        ```
- **when** a misspelt «term» is looked up
- **then** a PytestGivenError is raised with a spelling hint

## ✓ Handles are usable inline in a «sentence»
`tests/unit/capture/test_file_glossary.py::test_usable_inline_in_sentence`

- **given** a «markdown glossary» loaded from a Markdown file
    - 📎 Glossary file:
        ```
        # Glossary

        | Term | Meaning |
        |------|---------|
        | Guest  | A person booking. |
        | Room   | A bookable room. |
        | search | Look up options. |
        ```
- **when** its handles build a «sentence»
- **then** each slot becomes a «term ref»

## ✓ Calling a handle overrides its display
`tests/unit/capture/test_file_glossary.py::test_call_overrides_display`

- **given** a «markdown glossary» loaded from a Markdown file
    - 📎 Glossary file:
        ```
        # Glossary

        | Term | Meaning |
        |------|---------|
        | Guest  | A person booking. |
        | Room   | A bookable room. |
        | search | Look up options. |
        ```
- **when** a handle is called to name an «instance»
- **then** the «term ref» carries the overridden display

## ✓ An explicit kind column sets «term» kinds
`tests/unit/capture/test_file_glossary.py::test_explicit_kind_column`

- **given** a Markdown glossary with an explicit Kind column
    - 📎 Glossary file:
        ```
        | Term | Meaning | Kind |
        |---|---|---|
        | Guest | x | Actor |
        | Room | y | Work Object |
        | book | z | Activity |
        ```
- **when** the «markdown glossary» reads the Kind column
- **then** kinds come straight from the file, not «kind inference»

## ✓ A kind column can be selected by integer index
`tests/unit/capture/test_file_glossary.py::test_kind_column_by_integer_index`

- **given** a Markdown glossary with the kind in the third column
    - 📎 Glossary file:
        ```
        | Term | Meaning | Kind |
        |---|---|---|
        | Guest | x | Actor |
        | Room | y | Work Object |
        ```
- **when** the «markdown glossary» selects the kind column by index
- **then** the kinds are read from that column

## ✓ A `work_object` kind cell maps to the «work object» kind
`tests/unit/capture/test_file_glossary.py::test_work_object_underscore_alias`

- **given** a glossary whose Kind cell says work_object
    - 📎 Glossary file:
        ```
        | Term | Meaning | Kind |
        |---|---|---|
        | Room | y | work_object |
        ```
- **when** the «markdown glossary» parses the kind
- **then** it normalizes to the «work object» kind

## ✓ An unrecognized kind value is rejected
`tests/unit/capture/test_file_glossary.py::test_unrecognized_kind_value_raises` · diagnostics, validation

- **given** a glossary whose Kind cell holds an unknown value
    - 📎 Glossary file:
        ```
        | Term | Meaning | Kind |
        |---|---|---|
        | Guest | x | Wizard |
        ```
- **when** the «markdown glossary» loads the file
- **then** a PytestGivenError names the unrecognized kind

## ✓ A missing «glossary» file is refused as not found
`tests/unit/capture/test_file_glossary.py::test_missing_file_raises` · validation

- **given** a path to a file that does not exist
- **when** a «markdown glossary» is opened on that path
- **then** a PytestGivenError reports the file is not found

## ✓ A «term» cell with no alphanumeric characters is rejected
`tests/unit/capture/test_file_glossary.py::test_empty_id_term_cell_raises` · diagnostics, validation

- **given** a row whose «term» cell has no id-able characters
    - 📎 Glossary file:
        ```
        | Term | Meaning |
        |---|---|
        | @#$ | some definition |
        ```
- **when** the «markdown glossary» loads the file
- **then** a PytestGivenError is raised with file:line context

## ✓ A «markdown glossary» error about its tables names the file · 3 cases
`tests/unit/capture/test_file_glossary.py::test_table_errors_name_the_file` · diagnostics, validation

- **given** a glossary file with {problem}
- **given** that file on disk as bad.md
    - 📎 Glossary file — *see parameter table*
- **when** a «markdown glossary» loads it
- **then** a PytestGivenError names the file before the problem: {message}

| problem | Glossary file | message |
|---|---|---|
| no table | Glossary file | bad.md: found no Markdown pipe table |
| a header but no data rows | Glossary file | bad.md: the glossary file's Markdown table has no data rows |
| no Term column | Glossary file | bad.md: column 'Term' |

- **no table, bad.md: found no Markdown pipe table** — Glossary file:
    ```
    # no table here
    ```

- **a header but no data rows, bad.md: the glossary file's Markdown table has no data rows** — Glossary file:
    ```
    | Term | Meaning |
    |---|---|
    ```

- **no Term column, bad.md: column 'Term'** — Glossary file:
    ```
    | Word | Meaning |
    |---|---|
    | Guest | x |
    ```

## ✓ Duplicate rows for one «term» collapse only when identical · 2 cases
`tests/unit/capture/test_file_glossary.py::test_duplicate_rows_collapse_only_when_identical` · validation

- **given** two rows for one «term», with {identical definitions / different definitions}
    - 📎 Glossary file — *see parameter table*
- **when** the «markdown glossary» loads the file
- **then** the rows yield {outcome}
- **then** a refusal points at the second row as the conflict

| identical | Glossary file | outcome |
|---|---|---|
| true | Glossary file | one term |
| false | Glossary file | refused |

- **true, one term** — Glossary file:
    ```
    | Term | Meaning |
    |---|---|
    | Guest | First definition. |
    | Guest | First definition. |
    ```

- **false, refused** — Glossary file:
    ```
    | Term | Meaning |
    |---|---|
    | Guest | First definition. |
    | Guest | Second definition. |
    ```

## ✓ A blank definition normalizes to «undefined»
`tests/unit/capture/test_file_glossary.py::test_blank_definition_cell_normalizes_to_none`

- **given** a row whose definition cell is blank
    - 📎 Glossary file:
        ```
        | Term | Meaning |
        |---|---|
        | Guest |   |
        ```
- **when** the «markdown glossary» parses it
- **then** the «term» definition is None, i.e. «undefined»

## ✓ A «markdown glossary» is a closed vocabulary
`tests/unit/capture/test_file_glossary.py::test_a_markdown_glossary_declares_no_term_in_code` · validation

- **given** a «markdown glossary» loaded from a Markdown file
    - 📎 Glossary file:
        ```
        # Glossary

        | Term | Meaning |
        |------|---------|
        | Guest  | A person booking. |
        | Room   | A bookable room. |
        | search | Look up options. |
        ```
- **when** a name the file lacks is looked up
- **then** a PytestGivenError is raised
- **then** no new «term» was created
- **then** it offers no way to declare one

## ✓ A «markdown glossary» reads each «term»'s «glossary section» from the heading above it
`tests/unit/capture/test_file_glossary.py::test_section_from_nearest_heading` · spec/glossary-sections

- **given** a Markdown glossary with a table under each of two headings
    - 📎 Glossary file:
        ```
        # Glossary

        ## Booking

        | Term | Meaning |
        |---|---|
        | Guest | A person. |

        ## Stay

        | Term | Meaning |
        |---|---|
        | Room | A bookable room. |
        ```
- **when** a «markdown glossary» loads it
- **then** each «term» names the heading above its table

## ✓ A «term» repeated under two headings of a «markdown glossary» raises, identical rows included
`tests/unit/capture/test_file_glossary.py::test_exact_repeat_in_other_section_raises` · spec/glossary-sections

- **given** a Markdown glossary with the same row under two headings
    - 📎 Glossary file:
        ```
        ## Booking

        | Term | Meaning |
        |---|---|
        | Guest | A person. |

        ## Stay

        | Term | Meaning |
        |---|---|
        | Guest | A person. |
        ```
- **when** a «markdown glossary» loads it
- **then** a PytestGivenError names the line of the second row

## ✓ A «markdown glossary» reads «term paragraphs»
`tests/unit/capture/test_file_glossary.py::test_paragraph_glossary_reads_term_paragraphs` · spec/glossary-sections

- **given** a Markdown glossary of «term paragraphs» under `## Language`
    - 📎 Glossary file:
        ```
        # Ordering

        Receives and tracks customer orders.

        ## Language

        **Order**:
        A customer's request for goods, placed in one checkout.
        _Avoid_: Purchase, transaction

        **Invoice**:
        A request for payment sent to a customer after delivery, for one **Order**.
        _Avoid_: Bill, payment request
        ```
- **when** a `ParagraphGlossary` loads it
- **then** each «term» takes its definition from the lines under its bold name
- **then** the `_Avoid_:` line lists the words the «term» avoids
- **then** `## Language` holds the «terms» rather than naming a «glossary section»

## ✓ A «term»'s ID is its name as a URL-safe slug · 8 cases
`tests/unit/capture/test_glossary.py::test_term_ids_are_derived_as_url_safe_slugs`

- **given** the name {text}
- **when** it is slugified into a «term» id
- **then** the id is {slug}

| text | slug |
|---|---|
| 'Guest' | 'guest' |
| 'Order received' | 'order-received' |
| '  Work Object  ' | 'work-object' |
| 'do_the_thing' | 'do-the-thing' |
| 'Buy / sell' | 'buy-sell' |
| 'Guest #1' | 'guest-1' |
| 'café' | 'caf' |
| 'booking system' | 'booking-system' |

## ✓ A «term» name that leaves no slug is refused · 4 cases
`tests/unit/capture/test_glossary.py::test_a_term_name_that_leaves_no_slug_is_refused` · validation

- **given** the name {text}
- **when** it is slugified into a «term» id
- **then** a PytestGivenError reports the derived id is empty

| text |
|---|
| '---' |
| '   ' |
| '' |
| '###' |

## ✓ Calling an «actor» names a distinct «instance»
`tests/unit/capture/test_glossary.py::test_actor_call_returns_instance_with_distinct_display`

- **given** an «actor» handle for Guest
- **when** the «actor» is called with a name
- **then** an «instance» with a distinct display is returned

## ✓ Calling an «activity» records an «inflection» of the same «term»
`tests/unit/capture/test_glossary.py::test_activity_call_returns_inflection_sharing_term_identity`

- **given** an «activity» handle for confirm
- **when** the «activity» is called with a surface form
- **then** an «inflection» sharing the activity identity is returned

## ✓ Registering an «actor» returns a typed handle
`tests/unit/capture/test_glossary.py::test_glossary_actor_registers_and_returns_handle`

- **given** an empty glossary
- **when** an «actor» is registered with a definition
- **then** a handle carrying the «actor» kind is returned

## ✓ Re-registering a «term» is idempotent only with matching fields · 2 cases
`tests/unit/capture/test_glossary.py::test_re_registering_a_term_is_idempotent_only_with_matching_fields` · validation

- **given** an «actor» already registered with a definition
- **when** the same name is registered again, with {the same definition / a different definition}
- **then** the re-registration yields {outcome}
- **then** a refusal reports the conflict with the prior registration

| same_definition | outcome |
|---|---|
| true | one shared term |
| false | refused |

## ✓ The same name cannot be two different kinds
`tests/unit/capture/test_glossary.py::test_glossary_cross_kind_collision_raises` · validation

- **given** a name already registered as an «actor»
- **when** the same name is registered as an «activity»
- **then** a PytestGivenError reports the conflict with the prior registration

## ✓ Registering an «actor» captures its definition site
`tests/unit/capture/test_glossary.py::test_glossary_actor_captures_source`

- **given** a rootdir-aware glossary
- **when** an «actor» is registered
- **then** the «term» records a «source link» to this file

## ✓ `g.term` declares an «uncategorized» «term»
`tests/unit/capture/test_glossary.py::test_term_declares_uncategorized_term`

- **given** an empty glossary
- **when** a «term» is declared without a kind
- **then** the «term» is registered as «uncategorized»

## ✓ The lowercase «handle» form lowercases only capitalized words · 8 cases
`tests/unit/capture/test_glossary.py::test_lowercase_form_keeps_acronyms_and_mixed_case_words`

- **given** a «term» named {canonical}
- **when** its lowercase «handle» form is taken
- **then** it reads {lowered}

| canonical | lowered |
|---|---|
| 'Booking Request' | 'booking request' |
| 'LLM Call' | 'LLM call' |
| 'Check-In' | 'check-in' |
| 'Plan B' | 'plan B' |
| 'E-Mail' | 'e-mail' |
| 'LLM-Based Search' | 'LLM-based search' |
| 'iPhone' | 'iPhone' |
| 'McDonald' | 'McDonald' |

## ✓ The «S-form» and lowercase «handle» forms chain, and every reading stays the same «term» · 8 cases
`tests/unit/capture/test_glossary.py::test_s_form_chains_with_lowercase_form`

- **given** a «term» named {canonical}
- **when** the «handle» forms {forms} are applied in order
- **then** it reads {reading} and refers to the same «term»

| canonical | forms | reading |
|---|---|---|
| 'Room' | 's' | 'Rooms' |
| 'Room' | 'l.s' | 'rooms' |
| 'Room' | 's.l' | 'rooms' |
| 'Box' | 'l.s' | 'boxes' |
| 'Category' | 'l.s' | 'categories' |
| 'API Key' | 'l.s' | 'API keys' |
| 'API' | 's' | 'APIs' |
| 'book' | 's' | 'books' |

## ✓ The «S-form» and lowercase «handle» forms also apply to a called form
`tests/unit/capture/test_glossary.py::test_s_form_and_lowercase_form_apply_to_a_called_form`

- **given** a «term» named "Room"
- **when** it is called as "Deluxe Suite" and both forms are applied
- **then** it reads "deluxe suites" and refers to the same «term»

## ✓ Subscript looks up an already-declared «term»
`tests/unit/capture/test_glossary.py::test_subscript_get_only_returns_handle`

- **given** a glossary with one declared «term»
- **when** the name is looked up by subscript
- **then** the returned «term» is the declared one

## ✓ Subscripting an unknown name raises with a hint
`tests/unit/capture/test_glossary.py::test_subscript_unknown_name_raises_with_hint` · diagnostics, validation

- **given** a glossary with one declared «term»
- **when** a near-miss name is subscripted
- **then** a PytestGivenError is raised with a spelling hint

## ✓ A code «glossary» groups «terms» into «glossary sections»
`tests/unit/capture/test_glossary.py::test_section_terms_carry_it` · spec/glossary-sections

- **given** a «glossary» with a "Booking" section
- **when** a «term» is declared through the section and another outside it
- **then** only the first «term» carries the «glossary section»
- **then** the declared term records the line of the call in this file

## ✓ An attached file's format comes from its signature, and only an SVG's, which has none, from its extension · 5 cases
`tests/unit/capture/test_images.py::test_a_files_signature_beats_its_extension` · spec/image-attachments

- **given** a file named {name} that holds a {holds} image
- **when** a step attaches its path
- **then** it is recorded as {content_type}

| name | holds | content_type |
|---|---|---|
| shot.png | JPEG | image/jpeg |
| shot.svg | PNG | image/png |
| shot | PNG | image/png |
| shot.svg | SVG | image/svg+xml |
| SHOT.SVG | SVG | image/svg+xml |

## ✓ An «uncategorized» «term» takes its kind from the «slots» it fills · 4 cases
`tests/unit/capture/test_kind_inference.py::test_an_uncategorized_term_takes_its_kind_from_its_slots` · diagnostics

- **given** an «uncategorized» «term» filling the {slots} «slots», one «story» each
- **when** «kind inference» runs over the «stories»
- **then** the inferred kind is {kind}

| slots | kind |
|---|---|
| actor | actor |
| verb | activity |
| noun | object |
| actor, noun | actor |

## ✓ An «uncategorized» «term» filling incompatible «slots» is refused · 2 cases
`tests/unit/capture/test_kind_inference.py::test_an_uncategorized_term_in_incompatible_slots_is_refused` · diagnostics, validation

- **given** an «uncategorized» «term» filling the {slots} «slots», one «story» each
- **when** «kind inference» runs over the «stories»
- **then** a PytestGivenError names the «term» and the conflict

| slots |
|---|
| verb, actor |
| verb, noun |

## ✓ A declared kind must fit the «slot» its «term» fills · 9 cases
`tests/unit/capture/test_kind_inference.py::test_a_declared_kind_must_fit_its_slot` · diagnostics, validation

- **given** a «term» declared as {declared}
- **given** a «story» putting it in the {slot} «slot»
- **when** «kind inference» runs over the «story»
- **then** the declared kind is {outcome}
- **then** a refusal names the declared kind and the slot

| declared | slot | outcome |
|---|---|---|
| actor | actor | kept |
| activity | actor | refused |
| object | actor | refused |
| actor | verb | refused |
| activity | verb | kept |
| object | verb | refused |
| actor | noun | kept |
| activity | noun | refused |
| object | noun | kept |

## ✓ A «term» named only in the second «clause» of a «sentence» gets its kind inferred
`tests/unit/capture/test_kind_inference.py::test_infers_kinds_from_a_second_clause`

- **given** a glossary of «uncategorized» «term» entries
- **given** a «sentence» whose second «clause» starts at another «actor»
- **when** «kind inference» runs over its «story»
- **then** the first «term» of the second clause is an «actor»

## ✓ A declared kind's conflict names only the «stories» that put its «term» in the wrong «slot»
`tests/unit/capture/test_kind_inference.py::test_conflict_where_names_only_offending_stories` · diagnostics, validation

- **given** an «actor» «term» that also appears in a verb slot
- **when** «kind inference» runs over both «stories»
- **then** a PytestGivenError reports the declared actor in a verb slot
- **then** only the offending story is named in the message

## ✓ An inferred kind's conflict names only the «stories» whose «slots» disagree
`tests/unit/capture/test_kind_inference.py::test_inferred_conflict_where_excludes_unrelated_slot_stories` · diagnostics, validation

- **given** an «uncategorized» «term» used in verb, actor and noun slots
- **when** «kind inference» runs over all three «stories»
- **then** a PytestGivenError reports the verb-vs-actor conflict
- **then** only the verb and actor stories are named, not the noun one

## ✓ «Slot» positions alternate verb/noun after the «actor»
`tests/unit/capture/test_kind_inference.py::test_slot_for_maps_odd_positions_to_verb`

- **given** the five positions of a short clause
- **when** the «slot» rule is applied to each position
- **then** position 0 is the actor «slot», then verb and noun alternate

## ✓ A pipe table parses into «term» and definition rows
`tests/unit/capture/test_markdown_glossary.py::test_parses_default_columns`

- **given** a Markdown document with one pipe table
    - 📎 Markdown document:
        ```
        # Glossary

        | Term | Meaning |
        |------|---------|
        | Guest | A person booking. |
        | Room  | A bookable room. |
        ```
- **when** the parser reads it into rows for a «markdown glossary»
- **then** each row carries a «term», definition and source line

## ✓ Multiple tables in one file are merged
`tests/unit/capture/test_markdown_glossary.py::test_merges_multiple_tables`

- **given** a document containing two separate pipe tables
    - 📎 Markdown document:
        ```
        # Glossary

        | Term | Meaning |
        |------|---------|
        | Guest | A person booking. |
        | Room  | A bookable room. |

        ## More

        | Term | Meaning |
        |---|---|
        | Search | Look up. |
        ```
- **when** the parser reads the whole document
- **then** every table contributes its «term» rows

## ✓ Columns can be selected by header name
`tests/unit/capture/test_markdown_glossary.py::test_column_by_header_name_case_insensitive`

- **given** a table with custom, differently-cased header names
    - 📎 Markdown document:
        ```
        | Word | Note | Role |
        |---|---|---|
        | Guest | x | Actor |
        ```
- **when** the parser selects columns by header name
- **then** the named columns are matched case-insensitively

## ✓ Escaped pipes are preserved in cells
`tests/unit/capture/test_markdown_glossary.py::test_escaped_pipe_in_cell`

- **given** cells containing escaped pipe characters (\\\|)
    - 📎 Markdown document:
        ```
        | Term | Meaning |
        |---|---|
        | A\|B | pipe\|here |
        ```
- **when** the parser splits the row
- **then** the escaped pipe survives as a literal pipe

## ✓ A «markdown glossary» table the parser cannot read is refused, saying what is wrong · 3 cases
`tests/unit/capture/test_markdown_glossary.py::test_an_unreadable_glossary_table_is_refused` · diagnostics, validation

- **given** a Markdown document with {document}
    - 📎 Markdown document — *see parameter table*
- **given** the columns selected as {columns}, the rest left at their defaults
- **when** the parser reads the document
- **then** a PytestGivenError says {message}

| document | Markdown document | columns | message |
|---|---|---|---|
| no pipe table | Markdown document | {} | found no Markdown pipe table |
| one pipe table | Markdown document | {'term_column': 'Nope'} | column 'Nope' not found |
| one pipe table | Markdown document | {'definition_column': 5} | column index 5 is out of range |

- **no pipe table, {}, found no Markdown pipe table** — Markdown document:
    ```
    # Just a heading

    No tables here.
    ```

- **one pipe table, {'term_column': 'Nope'}, column 'Nope' not found** — Markdown document:
    ```
    # Glossary

    | Term | Meaning |
    |------|---------|
    | Guest | A person booking. |
    | Room  | A bookable room. |
    ```

- **one pipe table, {'definition_column': 5}, column index 5 is out of range** — Markdown document:
    ```
    # Glossary

    | Term | Meaning |
    |------|---------|
    | Guest | A person booking. |
    | Room  | A bookable room. |
    ```

## ✓ A «markdown glossary» reads the tables a GFM renderer shows, and no others · 6 cases
`tests/unit/capture/test_markdown_glossary.py::test_a_glossary_reads_the_tables_a_gfm_renderer_shows`

- **given** a Markdown document with {document}
    - 📎 Markdown document — *see parameter table*
- **when** the parser reads the document
- **then** it reads the term and definition rows {rows}

| document | Markdown document | rows |
|---|---|---|
| a table in a blockquote | Markdown document | \[('Quoted', 'yes')\] |
| a table in an indented code block | Markdown document | \[('Real', 'yes')\] |
| a separator row narrower than its header | Markdown document | \[('Real', 'yes')\] |
| a data row narrower than its header | Markdown document | \[('Short', '')\] |
| a table in a fenced code block | Markdown document | \[('Real', 'yes')\] |
| a pipe line with no separator row | Markdown document | \[('Real', 'yes')\] |

- **a table in a blockquote, \[('Quoted', 'yes')\]** — Markdown document:
    ```
    > | Term | Meaning |
    > |---|---|
    > | Quoted | yes |
    ```

- **a table in an indented code block, \[('Real', 'yes')\]** — Markdown document:
    ```
        | Term | Meaning |
        |---|---|
        | Code | no |

    | Term | Meaning |
    |---|---|
    | Real | yes |
    ```

- **a separator row narrower than its header, \[('Real', 'yes')\]** — Markdown document:
    ```
    | Term | Meaning |
    |---|
    | Odd | no |

    | Term | Meaning |
    |---|---|
    | Real | yes |
    ```

- **a data row narrower than its header, \[('Short', '')\]** — Markdown document:
    ```
    | Term | Meaning |
    |---|---|
    | Short |
    ```

- **a table in a fenced code block, \[('Real', 'yes')\]** — Markdown document:
    ````
    ```
    | Term | Meaning |
    |---|---|
    | Fake | nope |
    ```

    | Term | Meaning |
    |---|---|
    | Real | yes |
    ````

- **a pipe line with no separator row, \[('Real', 'yes')\]** — Markdown document:
    ```
    This line has a | in it but no separator follows.
    Next line is not a separator.

    | Term | Meaning |
    |---|---|
    | Real | yes |
    ```

## ✓ A «term» or kind cell is read as its plain text, with emphasis unwrapped · 8 cases
`tests/unit/capture/test_markdown_glossary.py::test_a_term_or_kind_cell_is_read_as_its_plain_text`

- **given** a {column} cell written as {cell}
- **when** the parser reads the row
- **then** the {column} is {plain}

| column | cell | plain |
|---|---|---|
| term | \*\*Scenario\*\* | Scenario |
| term | \*Step\* | Step |
| term | \`given\` | given |
| term | work_object | work_object |
| term | \`a\*b\*c\` | a\*b\*c |
| term | \_\_Scenario\_\_ | \_\_Scenario\_\_ |
| kind | \*\*Actor\*\* | Actor |
| kind | \`activity\` | activity |

## ✓ Definition markdown is left intact
`tests/unit/capture/test_markdown_glossary.py::test_leaves_definition_markdown_intact`

- **given** a definition cell rich with inline code
    - 📎 Markdown document:
        ```
        | Term | Meaning |
        |---|---|
        | Scenario | A test decorated with `@scenario(...)`. |
        ```
- **when** the parser reads the row
- **then** the definition keeps its markup for the tooltip

## ✓ A «step» pairs its «narration» with a «phase»
`tests/unit/capture/test_step_descriptor.py::test_context_manager_basic`

- **when** a given «step» descriptor is created
- **then** it carries the given «phase» and its «narration»

## ✓ A «step» opened outside a «scenario» warns rather than raising
`tests/unit/capture/test_step_descriptor.py::test_context_manager_unannotated_test_warns_instead_of_raises`

- **given** a «collector» recording inside an undecorated test
- **when** a given «step» is opened against it
- **then** a `PytestGivenWarning` is raised, not an error
- **then** it names the missing `@scenario`, so a suite can filter it

## ✓ «when_then» records the action and its outcome as siblings
`tests/unit/capture/test_step_descriptor.py::test_when_then_records_two_sibling_steps_on_clean_exit`

- **given** an «active scenario» in a local «collector»
- **when** a «when_then» block exits cleanly
- **then** a when and a sibling then «step» are recorded

## ✓ «when_then» pairs with an inner `pytest.raises`
`tests/unit/capture/test_step_descriptor.py::test_when_then_pairs_with_inner_pytest_raises`

- **given** an «active scenario» in a local «collector»
- **when** the «when_then» body raises and an inner pytest.raises swallows it
- **then** both sibling steps are still recorded

## ✓ «when_then» omits the then when the body raises uncaught
`tests/unit/capture/test_step_descriptor.py::test_when_then_omits_then_when_body_raises_uncaught` · validation

- **given** an «active scenario» in a local «collector»
- **when** the «when_then» body raises with nothing catching inside
- **then** only the when step is recorded — the outcome never held

## ✓ Inside a «when_then» body only a when may open, as a child of the action · 3 cases
`tests/unit/capture/test_step_descriptor.py::test_only_a_when_may_open_inside_a_when_then_body` · validation

- **given** an «active scenario» in a local «collector»
- **when** a {phase_name} «step» opens inside the «when_then» body
- **then** the inner «step» is {outcome}
- **then** a refusal reports the cross-phase nesting
- **then** no step is left open

| phase_name | outcome |
|---|---|
| when | nested |
| given | refused |
| then | refused |

## ✓ `@scenario` marks the test function without wrapping it
`tests/unit/capture/test_step_descriptor.py::test_scenario_marks_the_function_without_wrapping_it`

- **given** a test function taking one fixture
- **when** the function is decorated
- **then** the very same function comes back, keeping its signature
- **then** it is recognized as a «scenario», with its title; a plain function is not

## ✓ An «attachment» label must be plain text · 3 cases
`tests/unit/capture/test_step_descriptor.py::test_attach_rejects_a_non_str_label` · validation

- **given** a non-str «attachment» label of kind {label_kind}
- **when** it is attached
- **then** a PytestGivenError says «attachment» labels are plain text

| label_kind |
|---|
| lambda |
| t-string |
| not-a-string |

## ✓ A lambda is refused as the text of a «step» in a test body · 3 cases
`tests/unit/capture/test_step_descriptor.py::test_a_lambda_is_refused_in_a_test_body` · spec/lambda-text, validation

- **given** an «active scenario» in a local «collector»
- **when** a {phase_name} «step» opens on a lambda
- **then** a PytestGivenError says to pass the t-string itself

| phase_name |
|---|
| given |
| when |
| then |

## ✓ A «pin» takes a «sentence» handle from its «story», never a bare number or name · 3 cases
`tests/unit/capture/test_step_descriptor.py::test_a_pin_refuses_a_bare_sentence_number_or_name` · validation

- **given** the bare «sentence» reference {written}
- **when** a «step» is declared with it as its «pin»
- **then** a PytestGivenError shows the handle form

| written |
|---|
| 2 |
| cancel |
| \[1, 2\] |

## ✓ A «scenario» takes one «tag» as a string, or a list of them
`tests/unit/capture/test_step_descriptor.py::test_scenario_takes_one_tag_or_a_list_of_them`

- **given** the «tags» `pricing` and `ticket/HB-17`
- **when** one «scenario» is declared with `pricing` as a string, another with both in a list
- **then** the first has the one «tag», not one per letter
- **then** the second has both, in order

## ✓ «Tags» that are neither a string nor a sequence of strings are refused where they are written · 3 cases
`tests/unit/capture/test_step_descriptor.py::test_scenario_refuses_tags_that_are_no_strings` · validation

- **given** the argument tags={written}
- **when** a «scenario» is declared with it
- **then** a PytestGivenError says what `tags=` takes

| written |
|---|
| 3 |
| \['pricing', 3\] |
| {'pricing'} |

## ✓ An «actor» handle in a «clause» becomes a «term ref»
`tests/unit/capture/test_story.py::test_clause_dispatches_actor_to_clause_term_ref`

- **given** a Guest actor
- **given** a search activity
- **given** a Room work object
- **when** a «clause» is built from three glossary handles
- **then** the «actor» slot becomes a «term ref»

## ✓ An inflected «activity» keeps its «term» identity but shows the «inflection»
`tests/unit/capture/test_story.py::test_clause_dispatches_inflected_activity_to_clause_term_ref_with_inflected_display`

- **given** a Guest actor
- **given** a search activity
- **given** a Room work object
- **given** an «activity» handle called with an «inflection»
- **when** it takes the verb slot of a «clause»
- **then** the «term ref» shows the inflection over the same «activity»

## ✓ A bare string in a «clause» becomes a connective word
`tests/unit/capture/test_story.py::test_clause_dispatches_bare_string_to_clause_word`

- **given** a Guest actor
- **given** a search activity
- **given** a Room work object
- **when** a «clause» is built with a bare word between term nodes
- **then** the bare word becomes a «clause part» word, not a «term ref»

## ✓ A «clause» needs at least an «actor», an «activity» and a node
`tests/unit/capture/test_story.py::test_clause_rejects_fewer_than_three_parts` · validation

- **given** a Guest actor
- **given** a search activity
- **when** a «clause» of only two parts is built
- **then** a PytestGivenError rejects it as too short, counting the parts

## ✓ A «clause» position takes only the kinds its «slot» accepts · 12 cases
`tests/unit/capture/test_story.py::test_a_clause_position_takes_only_the_kinds_its_slot_accepts` · validation

- **given** a Guest actor
- **given** a search activity
- **given** a Room work object
- **given** a «term» declared as {kind}
- **when** a «clause» is built with it at position {position}
- **then** the «term» is {outcome}
- **then** a refusal names the position and the declared kind

| kind | position | outcome |
|---|---|---|
| actor | 0 | accepted |
| actor | 1 | refused |
| actor | 2 | accepted |
| object | 0 | refused |
| object | 1 | refused |
| object | 2 | accepted |
| activity | 0 | refused |
| activity | 1 | accepted |
| activity | 2 | refused |
| None | 0 | accepted |
| None | 1 | accepted |
| None | 2 | accepted |

## ✓ A bare string may fill any «slot» of a «clause», as a word · 3 cases
`tests/unit/capture/test_story.py::test_a_bare_string_may_fill_any_slot`

- **given** a Guest actor
- **given** a search activity
- **given** a Room work object
- **given** the bare string "plain"
- **when** a «clause» is built with it at position {position}
- **then** it becomes a «clause part» word there
- **then** the other parts stay «term refs»

| position |
|---|
| 0 |
| 1 |
| 2 |

## ✓ A «clause» may be fully bare words
`tests/unit/capture/test_story.py::test_clause_allows_fully_bare_words`

- **given** three plain words with no glossary handles
- **when** a «clause» is built from them
- **then** every part is a «clause part» word

## ✓ A connective word may join a second «actor» onto a «clause»
`tests/unit/capture/test_story.py::test_clause_allows_node_edge_alternation_with_connective`

- **given** an «actor», an «activity», a «work object» and a second actor
- **when** they form a five-part «clause» joined by a connective
- **then** even positions are term-ref nodes and the connective stays a word

## ✓ A «clause» may not end on a dangling edge
`tests/unit/capture/test_story.py::test_clause_rejects_dangling_edge` · validation

- **given** an «actor», «activity» and «work object» plus a connective
- **when** a clause ending on a connective edge is built
- **then** a PytestGivenError names the trailing arrow with no target

## ✓ A «sentence» built from loose parts holds them as one «clause»
`tests/unit/capture/test_story.py::test_sentence_single_clause_synthesizes_one_clause`

- **given** a Guest actor
- **given** a search activity
- **given** a Room work object
- **when** a «sentence» is built from handles directly
- **then** it wraps a single «clause»

## ✓ A «sentence» may hold several «clauses»
`tests/unit/capture/test_story.py::test_sentence_accepts_multiple_clauses`

- **given** a Guest actor
- **given** a search activity
- **given** a Room work object
- **given** two «clauses»
- **when** they are combined into one «sentence»
- **then** the sentence carries both clauses

## ✓ Mixing loose parts and prebuilt «clauses» is rejected
`tests/unit/capture/test_story.py::test_sentence_mixing_parts_and_clauses_raises` · validation

- **given** a Guest actor
- **given** a search activity
- **given** a Room work object
- **given** a prebuilt «clause»
- **when** it is combined with loose handles in one «sentence»
- **then** a PytestGivenError rejects the mix

## ✓ A «story» auto-numbers its «sentences» from one
`tests/unit/capture/test_story.py::test_story_auto_numbers_sentences_from_one`

- **given** a Guest actor
- **given** a search activity
- **given** a Room work object
- **when** a «story» is built from two «sentence» rows
- **then** the sentences are numbered 1 and 2

## ✓ A «story» derives its id from its title
`tests/unit/capture/test_story.py::test_story_derives_id_from_title`

- **given** a human-readable story title
- **when** a «story» is built from it
- **then** its id is the slugified title

## ✓ A «sentence» «handle» is looked up by name or by number
`tests/unit/capture/test_story.py::test_story_hands_out_a_sentence_by_name_and_by_number`

- **given** a Guest actor
- **given** a search activity
- **given** a Room work object
- **given** a «story» whose second «sentence» is named
- **when** the «sentence» is looked up by its name and by its number
- **then** both «handles» name sentence 2 of that «story»

## ✓ Iterating a «story» yields its «sentence» handles
`tests/unit/capture/test_story.py::test_iterating_a_story_yields_its_sentence_handles`

- **given** a Guest actor
- **given** a search activity
- **given** a Room work object
- **given** a «story» of two «sentences»
- **when** the «story» is iterated
- **then** it yields each «sentence» handle in order

## ✓ Looking up a missing «sentence» lists the ones the «story» has
`tests/unit/capture/test_story.py::test_story_lookup_miss_lists_the_sentences`

- **given** a Guest actor
- **given** a search activity
- **given** a Room work object
- **given** a «story» with an unnamed and a named «sentence»
- **when** an unknown name is looked up
- **then** a PytestGivenError lists the story's sentences

## ✓ Two «sentences» of one «story» cannot share a name
`tests/unit/capture/test_story.py::test_story_rejects_duplicate_sentence_names` · validation

- **given** a Guest actor
- **given** a search activity
- **given** a Room work object
- **given** two «sentences» both named "cancel"
- **when** a «story» is built from them
- **then** a PytestGivenError names the duplicate and both numbers

## ✓ A «sentence» name must be non-empty and unpadded · 3 cases
`tests/unit/capture/test_story.py::test_a_sentence_name_must_be_non_empty_and_unpadded` · validation

- **given** a Guest actor
- **given** a search activity
- **given** a Room work object
- **given** the «sentence» name {name}
- **when** a «sentence» is built with that name
- **then** a PytestGivenError says what a name must be

| name |
|---|
| '' |
| ' cancel' |
| 'cancel ' |

## ✓ Two «stories» with the same id collide
`tests/unit/capture/test_story.py::test_story_id_collision_raises_with_both_sites` · validation

- **given** a «story» already declared under an id
- **when** a second story is declared with the same slug
- **then** a PytestGivenError reports the id was already declared

## ✓ A «clause» may chain a second verb-object pair
`tests/unit/capture/test_story.py::test_clause_allows_second_verb_edge`

- **given** an «actor», two «activity» and two «work object» handles
- **when** they form a five-node «clause» (actor verb object verb object)
- **then** every slot is a «term ref», with no bare words

## ✓ A «markdown glossary»'s declared kind is checked when a «clause» is built
`tests/unit/capture/test_story.py::test_file_glossary_declared_kind_in_wrong_slot_raises` · validation

- **given** a «markdown glossary» declaring Room a work object
- **when** Room is placed in the verb «slot»
- **then** a PytestGivenError names the term and its declared kind

## ✓ A «slot» error names the «term», not its repr
`tests/unit/capture/test_story.py::test_slot_error_message_stays_compact` · diagnostics

- **given** a Guest actor
- **given** a Room work object
- **given** a search activity
- **when** a «work object» is placed in the verb slot
- **then** the message names the term without dumping the glossary
- **then** the message is short and free of dataclass reprs

## ✓ A non-handle «clause part» names its type
`tests/unit/capture/test_story.py::test_non_handle_part_names_its_type` · validation, diagnostics

- **given** a Guest actor
- **given** a Room work object
- **when** an int is passed where an «activity» handle belongs
- **then** a PytestGivenError names the offending type and the clause

## ✓ A «scenario title» can hold a parametrize argument and a «term ref»
`tests/unit/capture/test_template.py::test_a_title_holds_a_parametrize_argument_and_a_term_ref` · parametrization, spec/lambda-text

- **given** the «term» Guest of a «glossary»
- **when** a «scenario» is titled with a t-string over `case.nights` that also names the «term»
- **then** the title starts with the «term ref»
- **then** it keeps a slot for `nights`, to be filled from the parametrize column

## ✓ A «scenario title» takes a parametrize argument on its own, not in an expression · 9 cases
`tests/unit/capture/test_template.py::test_a_title_takes_bare_parametrize_arguments_only` · parametrization, spec/lambda-text, validation

- **given** the «scenario title» "up to {written}", as a t-string
- **when** a «scenario» is titled with it
- **then** a PytestGivenError says to parametrize the value as its own argument

| case ID | written |
|---|---|
| attribute | {case.room.name} |
| index | {case.rooms\[0\]} |
| arithmetic | {case.nights + 1} |
| reflected | {2 \* case.nights} |
| comparison | {case.nights > 1} |
| call | {str(case.nights)} |
| constant | {LIMIT} |
| condition | {case.nights or "no"} |
| nested-spec | {case.nights:{case.room}} |

## ✓ A decorator without its call is refused, instead of taking the function below it as its text
`tests/unit/capture/test_template.py::test_a_decorator_without_its_call_is_refused_and_calls_nothing` · spec/lambda-text, validation

- **given** a test function
- **when** a bare `@scenario` and a bare `@given` are put on it
- **then** each is refused, saying that a decorator needs its text
- **then** `@scenario` says to name a parametrize argument with `case`
- **then** `@given` says to call a function that writes the text in a lambda
- **then** the function was not called

## ✓ Identical «boolean phrases» in a «scenario title» are refused, since it would read the same in every row
`tests/unit/capture/test_template.py::test_a_title_refuses_identical_phrases_with_no_value_bound` · spec/boolean-phrases, validation

- **given** a «scenario title» with the same phrase on both sides of its format spec
- **when** a «scenario» is titled with it
- **then** a `PytestGivenError` quotes the spec

## ✓ A t-string interpolation records its rendered value and its expression
`tests/unit/capture/test_template.py::test_parse_tstring_single_interpolation`

- **given** a t-string step with one interpolated value
- **when** the t-string is parsed at runtime
- **then** the interpolation becomes a «narration» value part

## ✓ A t-string can interpolate an arbitrary expression
`tests/unit/capture/test_template.py::test_parse_tstring_expression`

- **given** a t-string step interpolating a computed expression
- **when** the t-string is parsed
- **then** it renders the result, its value part recording the full expression

## ✓ A «handle» in a t-string becomes a «term ref» showing what it was called with · 6 cases
`tests/unit/capture/test_template.py::test_a_tstring_term_ref_shows_what_its_handle_was_called_with`

- **given** the {name} handle from the glossary, called with {called_with}
- **when** the handle is interpolated into a t-string step
- **then** the step carries one «term ref», to {term_id}
- **then** it shows {display}

| name | called_with | term_id | display |
|---|---|---|---|
| Guest | None | guest | Guest |
| Guest | Alice | guest | Alice |
| Room | None | room | Room |
| Room | Deluxe Suite | room | Deluxe Suite |
| search | None | search | search |
| search | searches for | search | searches for |

## ✓ A «term ref» may not carry a format spec
`tests/unit/capture/test_template.py::test_tstring_term_ref_with_format_spec_raises` · validation

- **given** an «actor» handle interpolated with a format spec
- **when** the t-string is parsed
- **then** a PytestGivenError says a «term ref» takes no format spec

## ✓ A «markdown glossary» handle works in a t-string «step»
`tests/unit/capture/test_template.py::test_tstring_with_file_term_handle_emits_term_ref`

- **given** a «term» from a «markdown glossary»
- **when** it is interpolated into a t-string step
- **then** the step carries a single «term ref»

## ✓ A span holding a value, a placeholder or a «term ref» is refused
`tests/unit/capture/test_template.py::test_a_span_holding_a_value_is_refused` · validation

- **given** a code span around a t-string value, bold around a «term ref» and italics around a parametrize argument in a «scenario title»
- **when** the narration of each is built
- **then** each is refused, naming the part its span holds
- **then** each says the span would not render

## ✓ A «step» text or «scenario title» of the wrong type is refused where it is written · 2 cases
`tests/unit/capture/test_template.py::test_a_text_that_is_no_text_is_refused` · validation

- **given** a «scenario title» and a «step» of each phase
- **when** {text} is passed as the text of each
- **then** each is refused, saying which types a text can have

| text |
|---|
| 3 |
| None |

## ✓ `citations update` rewrites a stale «citation» to its target's glyph, text and summary
`tests/unit/citations/test_check.py::test_update_rewrites_a_stale_citation` · spec/citations

- **given** a «report» where the tag `checkout` has a passed and an xfailed «scenario»
- **given** a document citing the tag under another name, as all passed
    - 📎 document:
        ```
        ✅ [Checkout](https://example.org/report.html#tag=checkout) (1 ✅)
        ```
- **when** the document is updated
- **then** its glyph, text and summary read what the report says
    - 📎 updated document:
        ```
        🔵 [checkout](https://example.org/report.html#tag=checkout) (1 ✅ · 1 🔵)
        ```
- **then** no finding remains

## ✓ `citations update` refuses a document that changed while it ran
`tests/unit/citations/test_check.py::test_update_refuses_a_document_that_changed_while_it_ran`

- **given** a stale «citation» to rewrite
    - 📎 document:
        ```
        ❓ [Pay by card](https://example.org/report.html#scenario=t.py::test_pay)
        ```
- **when** another writer saves the document while the update analyzes it
- **then** the update refuses, saying the document changed
- **then** the other writer's save is what is on disk

## ✓ A plain «report link» claims only that its target exists
`tests/unit/citations/test_check.py::test_a_plain_report_link_claims_only_that_its_target_exists` · spec/citations

- **given** a «report» whose one «scenario» fails
- **given** a document linking it, and a deleted test, in its own words
    - 📎 document:
        ```
        See [how paying works](https://example.org/report.html#scenario=t.py::test_pay) and [refunds](https://example.org/report.html#scenario=t.py::test_refund).
        ```
- **when** the document is updated
- **then** only the link to the deleted test is a finding
- **then** the document is left as written

## ✓ A «citation» whose target left the «report» is marked ❓ and recovers once it is back
`tests/unit/citations/test_check.py::test_a_citation_to_a_gone_target_is_marked_and_recovers` · spec/citations

- **given** a «citation» of a passing «scenario»
    - 📎 document:
        ```
        ✅ [Pay by card](https://example.org/report.html#scenario=t.py::test_pay)
        ```
- **when** it is updated against a «report» that lacks the scenario
- **then** it is marked ❓, keeping its target and text
    - 📎 marked document:
        ```
        ❓ [Pay by card](https://example.org/report.html#scenario=t.py::test_pay)
        ```
- **then** it stays a finding
- **when** it is updated once the «report» holds the scenario again
- **then** it reads as current again

## ✓ A «citation» of any «case» cites the grouped «scenario» holding it
`tests/unit/citations/test_check.py::test_a_citation_of_any_case_cites_its_grouped_scenario` · spec/citations

- **given** a «report» where the «cases» `[a]` and `[c]` of `test_pour` group into one «scenario»
- **given** a document citing the «case» `[c]`
    - 📎 document:
        ```
        ✅ [Pour](https://example.org/report.html#scenario=t.py::test_pour%5Bc%5D)
        ```
- **when** the document is updated
- **then** the «citation» names its «scenario» by the node ID of `test_pour`
    - 📎 updated document:
        ```
        ✅ [Pour](https://example.org/report.html#scenario=t.py::test_pour)
        ```
- **then** no finding remains

## ✓ A «citation» keeps the emphasis its «scenario title» renders with
`tests/unit/citations/test_check.py::test_a_citation_keeps_the_emphasis_of_its_title` · spec/citations

- **given** a «report» whose «scenario title» sets a word in bold
- **given** a document with a placeholder «citation» of it
    - 📎 document:
        ```
        ? [](https://example.org/report.html#scenario=t.py::test_book)
        ```
- **when** the document is updated
- **then** its link text sets the word in bold too
    - 📎 updated document:
        ```
        ✅ [Books a **suite**](https://example.org/report.html#scenario=t.py::test_book)
        ```

## ✓ `citations update` repoints the «citation» of a renamed test by its unchanged «scenario title»
`tests/unit/citations/test_check.py::test_a_renamed_test_is_repointed_by_its_unchanged_title` · spec/citations

- **given** a «report» where `test_pay` was renamed `test_pay_by_card`, still titled "Pay by card"
- **given** a document whose «citation» still names `test_pay`
    - 📎 document:
        ```
        ✅ [Pay by card](https://example.org/report.html#scenario=t.py::test_pay)
        ```
- **when** the document is checked
- **then** the «citation» is a «citation finding» `update` fixes, naming `test_pay_by_card`
- **when** the document is updated
- **then** the «citation» names `test_pay_by_card`
    - 📎 updated document:
        ```
        ✅ [Pay by card](https://example.org/report.html#scenario=t.py::test_pay_by_card)
        ```
- **then** no finding remains

## ✓ A relative «report link» resolves from its document to where `--report-path` places the «report»
`tests/unit/citations/test_check.py::test_relative_links_resolve_from_the_documents_directory` · spec/citations

- **given** a «report» that stores no URL, placed at `examples/r.html`
- **given** a stale «citation» in `guide/doc.md` linking `../examples/r.html`
    - 📎 document:
        ```
        ✓ [Pay by card](../examples/r.html#scenario=t.py::test_pay)
        ```
- **when** the document is updated with that `--report-path`
- **then** the «citation» is read as one and its glyph rewritten
    - 📎 updated document:
        ```
        ✅ [Pay by card](../examples/r.html#scenario=t.py::test_pay)
        ```

## ✓ `--covering` keeps each «report link» whose target counts the «scenario», and each it cannot rule out · 9 cases
`tests/unit/citations/test_check.py::test_covering_keeps_the_links_that_may_cite_the_scenario` · spec/citations-list

- **given** a «report» where `test_pay` is tagged `checkout/card` and in a «story», `test_refund` tagged `checkout/refund`
- **given** a document holding the «report link» {link}
- **when** its links are checked, covering `test_pay`
- **then** the «report link» {is kept / is dropped}

| link | kept |
|---|---|
| ✅ \[Pay by card\](https://example.org/report.html#scenario=t.py::test_pay) | true |
| \[paying\](https://example.org/report.html#scenario=t.py::test_pay) | true |
| ✅ \[Refund\](https://example.org/report.html#scenario=t.py::test_refund) | false |
| ✅ \[checkout/card\](https://example.org/report.html#tag=checkout/card) (1 ✅) | true |
| ✅ \[checkout\](https://example.org/report.html#tag=checkout) (2 ✅) | true |
| ✅ \[checkout/refund\](https://example.org/report.html#tag=checkout/refund) (1 ✅) | false |
| ✅ \[s\](https://example.org/report.html#view=stories\&story=s) (1 ✅) | true |
| ✅ \[Gone\](https://example.org/report.html#scenario=t.py::test_gone) | true |
| ✅ \[search\](https://example.org/report.html#q=pay) | true |

## ✓ `citations update` writes a «narrated citation»'s body from the «report»
`tests/unit/citations/test_check.py::test_update_writes_a_narrated_citations_body` · spec/narrated-citations

- **given** a «report» whose «scenario» has two steps
- **given** a document holding a «narrated citation» of it, copied with an empty body
    - 📎 document:
        ```
        Paying:

        <details markdown="1">
        <summary>✅ <a href="https://example.org/report.html#scenario=t.py::test_pay">Pay by card</a></summary>

        </details>
        ```
- **when** the document is updated
- **then** its body holds the scenario's narration between blank lines
    - 📎 updated document:
        ```
        Paying:

        <details markdown="1">
        <summary>✅ <a href="https://example.org/report.html#scenario=t.py::test_pay">Pay by card</a></summary>

        - **given** a card
        - **then** it is paid

        </details>
        ```
- **then** no finding remains

## ✓ `citations check` reports a «narrated citation» whose body differs from the «report»
`tests/unit/citations/test_check.py::test_check_reports_a_stale_narrated_body` · spec/narrated-citations

- **given** a «report» whose «scenario» ends in "it is paid"
- **given** a document whose «narrated citation» of it still ends in "it is charged"
    - 📎 document:
        ```
        <details markdown="1">
        <summary>✅ <a href="https://example.org/report.html#scenario=t.py::test_pay">Pay by card</a></summary>

        - **given** a card
        - **then** it is charged

        </details>
        ```
- **when** the document is checked
- **then** one stale narration is the only «citation finding»
- **then** it names the first line that differs, written and expected

## ✓ A «narrated citation» leaves images out, so a new screenshot makes none stale
`tests/unit/citations/test_check.py::test_a_new_image_leaves_a_narrated_citation_current` · spec/narrated-citations, spec/image-attachments

- **given** a «narrated citation» of a «scenario» with a screenshot
    - 📎 document:
        ```
        <details markdown="1">
        <summary>✅ <a href="https://example.org/report.html#scenario=t.py::test_pay">Pay by card</a></summary>

        - **given** a card
        - **then** it is paid

        </details>
        ```
- **when** the document is checked after the screenshot changed
- **then** it has no finding
- **then** its body holds the steps alone

## ✓ A «narrated citation» of a tag or story is a «citation finding» `update` leaves · 2 cases
`tests/unit/citations/test_check.py::test_a_narrated_tag_citation_is_a_finding_update_leaves` · spec/narrated-citations

- **given** a «report» whose «scenario» is tagged `checkout` and covers the «story» `checkout`
- **given** a document with a «narrated citation» of the {target}, its glyph and body stale
    - 📎 document — *see parameter table*
- **when** the document is updated
- **then** a stray narration is the only «citation finding», one `update` cannot fix
- **then** the document is left as written

| target | document |
|---|---|
| tag | document |
| story | document |

- **tag** — document:
    ```
    <details markdown="1">
    <summary>❌ <a href="https://example.org/report.html#tag=checkout">checkout</a></summary>

    The checkout.

    </details>
    ```

- **story** — document:
    ```
    <details markdown="1">
    <summary>❌ <a href="https://example.org/report.html#view=stories&story=checkout">checkout</a></summary>

    The checkout.

    </details>
    ```

## ✓ A `<details>` block citing the «report» in any other shape is a mistyped «citation finding», never skipped · 4 cases
`tests/unit/citations/test_check.py::test_a_details_block_in_another_shape_is_a_mistyped_finding` · spec/narrated-citations

- **given** a document whose `<details>` block cites the «report» with {shape}
    - 📎 document — *see parameter table*
- **when** the document is updated
- **then** a mistyped «citation finding», saying {reason}, is the only one
- **then** the document is left as written

| shape | document | reason |
|---|---|---|
| an anchor with a class | document | its \<a> takes attributes besides href |
| a single-quoted href | document | its href is not in double quotes |
| no closing tag | document | no \</details> closes it |
| no blank line above it, below another one | document | a blank line must separate it from the HTML above it |

- **an anchor with a class, its \<a> takes attributes besides href** — document:
    ```
    <details markdown="1">
    <summary>✅ <a class="x" href="https://example.org/report.html#scenario=t.py::test_pay">Pay by card</a></summary>

    </details>
    ```

- **a single-quoted href, its href is not in double quotes** — document:
    ```
    <details markdown="1">
    <summary>✅ <a href='https://example.org/report.html#scenario=t.py::test_pay'>Pay by card</a></summary>

    </details>
    ```

- **no closing tag, no \</details> closes it** — document:
    ```
    <details markdown="1">
    <summary>✅ <a href="https://example.org/report.html#scenario=t.py::test_pay">Pay by card</a></summary>

    After.
    ```

- **no blank line above it, below another one, a blank line must separate it from the HTML above it** — document:
    ```
    <details markdown="1">
    <summary>✅ <a href="https://example.org/report.html#scenario=t.py::test_pay">Pay by card</a></summary>

    - **given** a card
    - **then** it is paid

    </details>
    <details markdown="1">
    <summary>✅ <a href="https://example.org/report.html#scenario=t.py::test_pay">Pay by card</a></summary>

    - **given** a card
    - **then** it is paid

    </details>
    ```

## ✓ A «narrated citation» copied from the «report» is current once `citations update` fills its body
`tests/unit/citations/test_check.py::test_a_narrated_citation_copied_from_the_report_is_current_once_filled` · spec/narrated-citations

- **given** a «report» whose «scenario title» holds a code span and an ampersand
- **given** the «narrated citation» the copy menu copies, pasted into a document
    - 📎 document:
        ```
        <details markdown="1">
        <summary>✅ <a href="https://example.org/report.html#scenario=t.py::test_pay">Pay <code>a&amp;b</code> &amp; more</a></summary>

        </details>
        ```
- **when** the document is updated
- **then** its body holds the scenario's narration
    - 📎 updated document:
        ```
        <details markdown="1">
        <summary>✅ <a href="https://example.org/report.html#scenario=t.py::test_pay">Pay <code>a&amp;b</code> &amp; more</a></summary>

        - **given** a card
        - **then** it is paid

        </details>
        ```
- **when** the updated document is checked
- **then** no finding remains

## ✓ A failing «narrated citation» has its body rewritten and stays a «citation finding»
`tests/unit/citations/test_check.py::test_a_failed_narrated_citation_has_its_body_rewritten_and_stays_a_finding` · spec/narrated-citations

- **given** a «report» whose «scenario» fails
- **given** a document holding a «narrated citation» of it, copied with an empty body
    - 📎 document:
        ```
        <details markdown="1">
        <summary>✅ <a href="https://example.org/report.html#scenario=t.py::test_pay">Pay by card</a></summary>

        </details>
        ```
- **when** the document is updated
- **then** its glyph reads ❌ and its body holds the narration
    - 📎 updated document:
        ```
        <details markdown="1">
        <summary>❌ <a href="https://example.org/report.html#scenario=t.py::test_pay">Pay by card</a></summary>

        - **given** a card
        - **then** it is paid

        </details>
        ```
- **then** the failure is the only finding that remains

## ✓ `citations update` adds `markdown="1"` to a «narrated citation»'s opening tag, keeping its other attributes · 5 cases
`tests/unit/citations/test_check.py::test_an_opening_tag_lacking_markdown_1_gains_it_keeping_other_attributes` · spec/narrated-citations

- **given** a current «narrated citation» whose opening tag is {opening}
- **when** the document is checked
- **then** a stale opening tag is the only «citation finding», naming its fix
- **when** the document is updated
- **then** the opening tag reads {expected}

| opening | expected |
|---|---|
| \<details open> | \<details markdown="1" open> |
| \<details open markdown="0"> | \<details open markdown="1"> |
| \<details markdown='block'> | \<details markdown="1"> |
| \<details markdown> | \<details markdown="1"> |
| \<details title="see markdown here"> | \<details markdown="1" title="see markdown here"> |

## ✓ A «narrated citation» in a list item or blockquote has its body written under that prefix · 2 cases
`tests/unit/citations/test_check.py::test_a_body_under_a_list_item_or_blockquote_is_written_under_its_prefix` · spec/narrated-citations

- **given** a «narrated citation» copied with an empty body into a {container}
    - 📎 document — *see parameter table*
- **when** the document is updated
- **then** each body line carries the container's prefix
    - 📎 updated document — *see parameter table*
- **then** a check of the updated document finds nothing

| container | document | updated document |
|---|---|---|
| list item | document | updated document |
| blockquote | document | updated document |

- **list item** — document:
    ```
    - Paying:

      <details markdown="1">
      <summary>✅ <a href="https://example.org/report.html#scenario=t.py::test_pay">Pay by card</a></summary>

      </details>
    ```

- **list item** — updated document:
    ```
    - Paying:

      <details markdown="1">
      <summary>✅ <a href="https://example.org/report.html#scenario=t.py::test_pay">Pay by card</a></summary>

      - **given** a card
      - **then** it is paid

      </details>
    ```

- **blockquote** — document:
    ```
    > <details markdown="1">
    > <summary>✅ <a href="https://example.org/report.html#scenario=t.py::test_pay">Pay by card</a></summary>
    >
    > </details>
    ```

- **blockquote** — updated document:
    ```
    > <details markdown="1">
    > <summary>✅ <a href="https://example.org/report.html#scenario=t.py::test_pay">Pay by card</a></summary>
    >
    > - **given** a card
    > - **then** it is paid
    >
    > </details>
    ```

## ✓ A «citation» of a «term» rolls up the «scenarios» that reference it
`tests/unit/citations/test_check.py::test_a_term_citation_rolls_up_the_scenarios_that_reference_it` · spec/term-citations

- **given** a «report» with a passed and an xfailed «scenario» holding a «term ref» to the «term» `Guest`, and a failed one holding none
- **given** a document with a «citation» of the term, its glyph typed
    - 📎 document:
        ```
        ? [guests](https://example.org/report.html#view=glossary&term=guest)
        ```
- **when** the document is updated
- **then** it reads the canonical name, and the rollup of the two scenarios
    - 📎 updated document:
        ```
        🔵 [Guest](https://example.org/report.html#view=glossary&term=guest) (1 ✅ · 1 🔵)
        ```
- **then** no finding remains

## ✓ A «term» no «scenario» references reads as having no «scenarios»
`tests/unit/citations/test_check.py::test_a_term_no_scenario_references_reads_as_having_no_scenarios` · spec/term-citations

- **given** a «report» whose «glossary» holds an unused term
- **given** a document with a «citation» of the term
    - 📎 document:
        ```
        ✅ [Guest](https://example.org/report.html#view=glossary&term=guest) (1 ✅)
        ```
- **when** the document is updated
- **then** it reads `🟠` and `(no scenarios)`
    - 📎 updated document:
        ```
        🟠 [Guest](https://example.org/report.html#view=glossary&term=guest) (no scenarios)
        ```
- **then** no finding remains

## ✓ A «term» missing from the «report» is a «citation finding», for a «citation» and a plain «report link» alike
`tests/unit/citations/test_check.py::test_a_term_missing_from_the_report_is_a_finding` · spec/term-citations

- **given** a «report» whose «glossary» lacks the term `Guest`
- **given** a document with a «citation» of the term and a plain «report link» to it
    - 📎 document:
        ```
        ✅ [Guest](https://example.org/report.html#view=glossary&term=guest) (1 ✅)

        [our guests](https://example.org/report.html#view=glossary&term=guest)
        ```
- **when** the document is updated
- **then** each link is a `missing` finding
- **then** the citation's glyph becomes `❓` and its summary goes
    - 📎 updated document:
        ```
        ❓ [Guest](https://example.org/report.html#view=glossary&term=guest)

        [our guests](https://example.org/report.html#view=glossary&term=guest)
        ```

## ✓ `citations update` writes a «defining citation»'s body from the «term»'s definition
`tests/unit/citations/test_check.py::test_update_writes_a_defining_citations_body` · spec/term-citations

- **given** a «report» with a defined «term»
- **given** a document holding a «defining citation» of it, copied with an empty body
    - 📎 document:
        ```
        <details markdown="1">
        <summary>✅ <a href="https://example.org/report.html#view=glossary&term=guest">Guest</a> (1 ✅)</summary>

        </details>
        ```
- **when** the document is updated
- **then** its body holds the definition between blank lines
    - 📎 updated document:
        ```
        <details markdown="1">
        <summary>✅ <a href="https://example.org/report.html#view=glossary&term=guest">Guest</a> (1 ✅)</summary>

        Someone staying at the hotel.

        </details>
        ```
- **then** no finding remains

## ✓ An undefined «term»'s «defining citation» has an empty body, and `citations update` empties one that holds text
`tests/unit/citations/test_check.py::test_an_undefined_terms_defining_citation_has_an_empty_body` · spec/term-citations

- **given** a «report» whose «term» has no definition
- **given** a document with a «defining citation» of it whose body holds an old definition
    - 📎 document:
        ```
        <details markdown="1">
        <summary>✅ <a href="https://example.org/report.html#view=glossary&term=guest">Guest</a> (1 ✅)</summary>

        Someone staying at the hotel.

        </details>
        ```
- **when** the document is updated
- **then** a stale definition is reported
- **then** its body is empty
    - 📎 updated document:
        ```
        <details markdown="1">
        <summary>✅ <a href="https://example.org/report.html#view=glossary&term=guest">Guest</a> (1 ✅)</summary>

        </details>
        ```
- **then** the emptied block has no «citation finding»

## ✓ A «defining citation»'s body shows the definition as the «report» shows it
`tests/unit/citations/test_check.py::test_a_defining_citations_body_shows_the_definition_as_the_report_does` · spec/term-citations

- **given** a «term» whose definition has a code span, emphasis, a link, an HTML tag and a line break
    - 📎 definition:
        ```
        Reads `x` *closely*, see [docs](y)
        and <b>never</b> close </details>
        ```
- **when** a «defining citation» of it is updated
- **then** the spans stay markup, and the link and the tags stay literal text
    - 📎 updated document:
        ```
        <details markdown="1">
        <summary>✅ <a href="https://example.org/report.html#view=glossary&term=guest">Guest</a> (1 ✅)</summary>

        Reads `x` *closely*, see \[docs\](y)<br>and \<b>never\</b> close \</details>

        </details>
        ```
- **then** rendered, the body reads as the «report» renders the definition
- **then** the updated document is current

## ✓ `--covering` keeps a «citation» of a «term» that counts the «scenario»
`tests/unit/citations/test_check.py::test_covering_keeps_a_term_citation_that_counts_the_scenario` · spec/term-citations

- **given** a «report» with two «terms», one used by the «scenario» `test_stay`
- **given** a document citing both terms, and plainly linking the used one
    - 📎 document:
        ```
        ✅ [Guest](https://example.org/report.html#view=glossary&term=guest) (1 ✅)

        🟠 [Host](https://example.org/report.html#view=glossary&term=host) (no scenarios)

        [our guests](https://example.org/report.html#view=glossary&term=guest)
        ```
- **when** the document is checked with `--covering` that scenario
- **then** the used term is listed, as a citation and as a plain link

## ✓ A failed «scenario» holding a «term ref» fails the «citation» of its «term»
`tests/unit/citations/test_check.py::test_a_failed_scenario_using_a_term_fails_its_citation` · spec/term-citations

- **given** a «report» where a failed «scenario» uses `Guest`
- **given** a document with a «citation» of the term, read as passed
    - 📎 document:
        ```
        ✅ [Guest](https://example.org/report.html#view=glossary&term=guest) (1 ✅)
        ```
- **when** the document is updated
- **then** its glyph and summary read `❌`
    - 📎 updated document:
        ```
        ❌ [Guest](https://example.org/report.html#view=glossary&term=guest) (1 ❌)
        ```
- **then** a `failed` «citation finding» remains, blaming a scenario using the term

## ✓ Attachments pair by label in a «delta report», a repeated label pairing its unchanged ones first
`tests/unit/delta/test_attachments.py::test_a_repeated_label_pairs_its_unchanged_attachments_first` · delta, spec/delta-report

- **given** a before «step» attaching two responses and a receipt, and an after one attaching the receipt first and a new response ahead of the two
- **when** their «attachments» are aligned
- **then** the receipt pairs with the receipt, unchanged
- **then** the new response is added
- **then** the two responses pair with their equals, unchanged

## ✓ A reworded line of a changed attachment carries its word diff in a «delta report»
`tests/unit/delta/test_attachments.py::test_a_similar_line_is_modified_with_its_word_diff` · delta, spec/delta-report

- **given** a before and an after «attachment» whose one line has one word reworded
- **when** the two «attachments» are aligned
- **then** the «attachment» is changed and its line is modified
- **then** the modified line marks the reworded word removed and added

## ✓ A grouped scenario's «scenario identity» survives its first «case» changing
`tests/unit/delta/test_build.py::test_a_grouped_identity_survives_its_first_case_changing` · delta, spec/delta-report

- **given** a grouped scenario whose first «case» is `t[1]` before and a new `t[0]` after
- **when** a «delta report» is built
- **then** both sides have the «scenario identity» `t.py::t`
- **then** the two pair by it, changed by the added case

## ✓ A «per-case scenario»'s «scenario identity» is its full «node ID»
`tests/unit/delta/test_build.py::test_a_per_case_identity_is_its_full_node_id` · delta, spec/delta-report

- **given** «per-case scenarios» `t[a]` and `t[b]`, and a `t[c]` only after
- **when** a «delta report» is built
- **then** `t[a]` and `t[b]` are unchanged, each under its own node ID
- **then** `t[c]` is added

## ✓ A «case» pairs by its values, unless it is a «per-case scenario» · 2 cases
`tests/unit/delta/test_build.py::test_a_per_case_scenario_never_pairs_by_values` · delta, parametrization, spec/delta-report

- **given** a «case» whose custom «case ID» `happy` becomes `happy-hour`
    - **given** `group_parametrized` is {group_parametrized}
- **when** a «delta report» is built
- **then** the «case» pairs by its values: {group_parametrized}
- **then** the scenario reads as {changes}

| group_parametrized | changes |
|---|---|
| true | changed |
| false | removed and added |

## ✓ A moved test file pairs by its unique «scenario title»
`tests/unit/delta/test_build.py::test_a_moved_test_file_pairs_by_its_unique_title` · delta, spec/delta-report

- **given** a scenario moved from `a.py` to `b.py` with its «scenario title» kept and a tag added
- **when** a «delta report» is built
- **then** the two pair by «scenario title»
- **when** a second after scenario has the same «scenario title»
- **then** nothing pairs: the old one is removed and both new ones added

## ✓ «Pairing» on the rewritten «scenario identity» keeps a reused ID honest
`tests/unit/delta/test_build.py::test_pairing_on_the_rewritten_identity_keeps_a_reused_id_honest` · delta, spec/delta-report

- **given** a «rename log» entry renaming `A` to `B`
- **given** before holds `A`, after holds `B` and a new test that took the name `A`
- **when** a «delta report» is built
- **then** the old `A` pairs with `B` through the rename log
- **then** the new `A` is added

## ✓ What doesn't make a scenario changed in a «delta report»
`tests/unit/delta/test_build.py::test_what_does_not_make_a_scenario_changed` · delta, spec/delta-report

- **given** a parametrized scenario, moved and renamed through the «rename log»
- **given** its after side differs in module, source, duration, error message, fixture name, story IDs and pins
- **when** a «delta report» is built
- **then** the scenario is unchanged and nothing is listed

## ✓ What makes a scenario changed in a «delta report»
`tests/unit/delta/test_build.py::test_what_makes_a_scenario_changed` · delta, spec/delta-report

- **given** seven scenarios whose after sides each differ in one of title, step, tag, status, reason, parameter table and attachment
- **when** a «delta report» is built
- **then** each is changed, and its «changed parts» name what differs

## ✓ A changed attachment cell counts as attachments and an added case's cell as parameters in a «delta report»
`tests/unit/delta/test_build.py::test_an_attachment_cell_change_counts_only_as_attachments` · delta, spec/delta-report

- **given** a grouped scenario whose paired «case» changes its page cell, and one that adds a «case» with a page cell
- **when** a «delta report» is built
- **then** the first scenario's one «changed part» is attachments, and its changed cell sits under the page column
- **then** the second scenario's one «changed part» is parameters, from its added «case»

## ✓ A schema version mismatch is refused, naming both versions
`tests/unit/delta/test_build.py::test_a_schema_version_mismatch_is_refused_naming_both_versions` · delta, spec/delta-report

- **given** a before report at the current schema version and an after report without one
- **when** the reports are checked
- **then** the error names both versions, says to regenerate the older report with the recorder that wrote it, and points a pytest suite at the delta skill

## ✓ A «rename log» chain ends at the last «scenario identity» present in the after report
`tests/unit/delta/test_chains.py::test_a_chain_ends_at_the_last_identity_present_in_after` · delta, spec/delta-report

- **given** a «rename log» renaming A to B, and later B to C
- **when** the before identity A is rewritten against reports that end at B or C
- **then** A ends at C when C exists, and at B when only B does

## ✓ A chain that reaches nothing in the after report rewrites nothing, silently
`tests/unit/delta/test_chains.py::test_a_chain_that_reaches_nothing_in_after_rewrites_nothing` · delta, spec/delta-report

- **given** a «rename log» renaming A to B
- **when** the after report holds neither A nor B
- **then** nothing is rewritten and nothing is warned about

## ✓ An entry whose rev predates the range is skipped, so a reused «scenario identity» pairs with its old self
`tests/unit/delta/test_chains.py::test_an_entry_whose_rev_predates_the_range_is_skipped` · delta, spec/delta-report

- **given** a «rename log» entry renaming A to B at rev v1
- **when** v1 predates the range and both A and B exist in the after report
- **then** A is not rewritten
- **when** the same entry falls inside the range
- **then** A is rewritten to B, though the after report holds an A too

## ✓ A swap goes through a name neither test has, and a plain swap is a merge
`tests/unit/delta/test_chains.py::test_a_swap_goes_through_a_name_neither_test_has` · delta, spec/delta-report

- **given** a «rename log» swapping A and B through tmp
- **given** a «rename log» that writes the swap as A to B, then B to A
- **when** both are applied to before and after reports holding A and B
- **then** the routed swap rewrites A to B and B to A
- **then** the plain swap rewrites neither, and warns once naming both entries

## ✓ A cases map from a later release leaves an earlier range alone
`tests/unit/delta/test_chains.py::test_a_cases_map_from_a_later_release_leaves_an_earlier_range_alone` · delta, spec/delta-report

- **given** a «rename log» that renames test_pricing to test_price_list at v0.6.0 and renames the case happy-hour at v0.7.0
- **when** v0.5, where the test is still test_pricing, is compared with a later one
- **then** test_pricing is rewritten to test_price_list
- **then** against v0.6, happy-hour keeps its ID and 1.5-True becomes 2.0-True
- **then** against v0.7, happy-hour becomes happy-hour-weekdays

## ✓ A value compares by what it renders, not its source expression
`tests/unit/delta/test_narration.py::test_a_value_compares_by_what_it_renders` · delta, spec/delta-report

- **given** a «narration» that interpolates 200 ml from the expression volume
- **given** a plain narration that reads the same
- **when** the two are compared
- **then** they are equal

## ✓ A placeholder compares by the column it points at
`tests/unit/delta/test_narration.py::test_a_placeholder_compares_by_its_column` · delta, spec/delta-report

- **given** a before placeholder whose column pairs with the after column `derived:1`
- **given** an after placeholder of another name and format spec in that column
- **when** the two are compared
- **then** they are equal
- **when** the before placeholder is read without the column pairing
- **then** they differ

## ✓ A placeholder with «boolean phrases» also compares by its phrases, which show in the step
`tests/unit/delta/test_narration.py::test_a_placeholder_with_boolean_phrases_compares_by_its_phrases` · delta, spec/delta-report

- **given** a placeholder with two «boolean phrases»
- **when** the true phrase is reworded on the same column
- **then** they differ
- **when** only the spaces around the phrases change
- **then** they are equal, since the step shows the same phrases
- **when** the phrases are diffed by word
- **then** the placeholder reads removed and added whole

## ✓ A «term ref» compares equal across a rename of its «term», in any spelling of the name
`tests/unit/delta/test_narration.py::test_a_term_ref_compares_equal_across_a_rename_of_its_term` · delta, spec/delta-report

- **given** a before «term ref» reading "room", and a «rename log» renaming room to suite
- **when** it is compared with "Suite" and with "suites", the «S-form»
- **then** "Suite" is equal and the «S-form» differs
- **when** "room" is compared with "Room", without a rename
- **then** they differ
- **when** two «instances» of guest, Alice and Bob, are compared
- **then** they differ

## ✓ A word diff keeps «term refs», placeholders and inline spans whole
`tests/unit/delta/test_narration.py::test_a_word_diff_keeps_term_refs_placeholders_and_spans_whole` · delta, spec/delta-report

- **given** the before narration `the **later** booking is cancelled`
- **given** the after narration `the **late** {Booking} is cancelled and refunded`, with a «term ref» to booking
- **when** the two are diffed by word
- **then** the bold span and the «term ref» that replaced booking are each marked whole, and the added words follow the unchanged ones
- **when** the placeholder points at another column in the after narration
- **then** the placeholder reads removed and added whole

## ✓ A «rename log» entry with neither `new` nor `cases` is refused, naming the entry
`tests/unit/delta/test_renames.py::test_an_entry_without_new_or_cases_is_malformed` · delta, spec/delta-report

- **given** a «rename log» whose second scenario entry only names `old`
- **when** it is parsed
- **then** the error names `[[scenario]] #2`

## ✓ A reworded «step» reads as modified, an unrelated one as removed and added
`tests/unit/delta/test_steps.py::test_a_reworded_step_reads_as_modified` · delta, spec/delta-report

- **given** a before and an after «step» list of one booking story
- **when** the two are aligned
- **then** the reworded When and Then are modified between the two unchanged steps
- **then** the modified Then carries the words that changed
- **when** a Then is swapped for a wholly different one
- **then** the old Then is removed and the new one added

## ✓ A removed and an added scenario with nearly the same steps are a «suggested match», never applied
`tests/unit/delta/test_suggestions.py::test_nearly_the_same_steps_are_a_suggested_match_never_applied` · delta, spec/delta-report

- **given** a scenario removed, and one added under another name with one step reworded
- **when** the delta is built
- **then** it records the two as a suggested match
- **then** the scenarios stay removed and added, never paired

## ✓ A «suggested match» of two «per-case scenarios» is the rename-log entry pairing them
`tests/unit/delta/test_suggestions.py::test_a_suggested_match_reads_as_a_rename_log_entry` · delta, spec/language-neutral-schema

- **given** a «per-case scenario» t.py::test_stay of case 2-nights removed, and one of case two-nights added with the same steps, beside a plain scenario added with them too
- **when** the delta is built
- **then** it suggests a \[\[scenario\]\] entry on the scenario's id, with no new id and the case renamed in cases
- **then** the plain scenario is no candidate, as no entry turns a per-case scenario into one
- **then** copied into the rename log as it is, the entry pairs the two cases, leaving the plain scenario the only change and nothing to suggest

## ✓ An added column keeps the «parameter table» paired case by case
`tests/unit/delta/test_table.py::test_an_added_column_keeps_the_table_paired_case_by_case` · delta, parametrization, spec/delta-report

- **given** a «parameter table» of n and big, and one gaining a size column that changes every generated «case ID»
- **when** the two are aligned
- **then** the «pairing» of both «cases» is by their values, without a changed cell
- **then** the size column is added and the other two pair by name
- **then** the table changed

## ✓ An inserted «case» doesn't shift the positional IDs' pairing
`tests/unit/delta/test_table.py::test_an_inserted_case_does_not_shift_the_positional_ids_pairing` · delta, parametrization, spec/delta-report

- **given** a «parameter table» of objects A and B with the positional IDs order0 and order1, and one with a new object Z in front of them
- **when** the two are aligned
- **then** A and B pair by their values, and Z is added

## ✓ A renamed argname pairs when its values did not change
`tests/unit/delta/test_table.py::test_a_renamed_argname_pairs_when_its_values_did_not_change` · delta, parametrization, spec/delta-report

- **given** a «parameter table» with a euros column, and one naming it eur
- **when** the two are aligned
- **then** euros and eur pair as one column, by their values
- **then** the table changed, though no cell did

## ✓ A value changed under a generated «case ID» reads as removed and added
`tests/unit/delta/test_table.py::test_a_value_changed_under_a_generated_case_id_reads_as_removed_and_added` · delta, parametrization, spec/delta-report

- **given** a «parameter table» whose case 2-True became 3-True
- **when** the two are aligned, with and without a rename-log rewrite
- **then** without the rewrite one case is removed and one added
- **then** with the rewrite they pair by the rename log, the n cell changed

## ✓ A renamed «term» pairs only through a `[[term]]` entry in the «rename log»
`tests/unit/delta/test_terms.py::test_a_renamed_term_pairs_only_through_a_term_entry` · delta, spec/delta-report

- **given** a «glossary» whose guest term is called visitor in the next one, and a «rename log» with a `[[term]]` entry for guest
- **when** the terms are aligned with and without the entry
- **then** the entry pairs them, and the renamed term reads as changed
- **then** without the entry the term is removed and the new one added
- **then** a narration ref to guest is rewritten to visitor with the entry

## ✓ A «term» whose kind changed is listed twice
`tests/unit/delta/test_terms.py::test_a_term_whose_kind_changed_is_listed_twice` · delta, spec/delta-report

- **given** a «term» that is an object in one «glossary» and an actor in the next
- **when** the terms are aligned
- **then** it is removed under its old kind and added under its new one
- **then** narration refs to it still compare as the same term

## ✓ A «term» whose «avoided words» alone changed is listed as changed
`tests/unit/delta/test_terms.py::test_a_term_whose_avoided_words_alone_changed_is_changed` · delta, spec/delta-report

- **given** a «glossary» whose Guest avoids "Customer", and one that also avoids "Client"
- **when** the terms are aligned
- **then** Guest is listed as changed

## ✓ A «parametrized scenario» takes the «status» of its worst «case»: failed, then error, then xfailed, then passed, then skipped · 8 cases
`tests/unit/grouping/test_grouping.py::test_a_parametrized_scenario_takes_its_worst_cases_status` · parametrization

- **given** «Cases» of one «parametrized scenario» that ended {statuses}, each xfailed one for the reason "planned"
- **when** the «grouping» pass collapses them
- **then** the «scenario» is {status}
- **then** its xfail reason is {reason}

| statuses | status | reason |
|---|---|---|
| passed, failed, skipped | failed | None |
| xfailed, failed | failed | None |
| error, failed | failed | None |
| xfailed, error | error | None |
| passed, xfailed | xfailed | planned |
| skipped, xfailed | xfailed | planned |
| skipped, passed | passed | None |
| skipped, skipped | skipped | None |

## ✓ A «parametrized scenario» shows only the skip or xfail reason all its «cases» share · 4 cases
`tests/unit/grouping/test_grouping.py::test_a_group_shows_a_reason_only_its_cases_share` · parametrization

- **given** two {status} «cases», one saying {first} and one saying {second}
- **when** the «cases» are «grouped»
- **then** the «parametrized scenario» is {status}, showing the reason {shared} beside it

| case ID | status | first | second | shared |
|---|---|---|---|---|
| skipped-different | skipped | needs a database | needs a service | None |
| skipped-shared | skipped | needs a database | needs a database | needs a database |
| xfailed-different | xfailed | flaky | slow | None |
| xfailed-shared | xfailed | flaky | flaky | flaky |

## ✓ A skipped «case» shows its reason in the «parameter table»
`tests/unit/grouping/test_grouping.py::test_skipped_case_shows_its_reason_in_the_parameter_table` · parametrization, spec/language-neutral-schema

- **given** a passed «case» and one skipped for the reason "needs a grinder"
- **when** the «cases» are «grouped»
- **then** the skipped «case» holds the reason, and the grouped «scenario» holds none of its own
- **then** the Markdown report's row of the skipped «case» reads "skipped: needs a grinder"

## ✓ A «parametrized scenario» keeps its place among the «scenarios» around it
`tests/unit/grouping/test_grouping.py::test_group_parametrized_keeps_source_order` · parametrization

- **given** a plain «scenario» between two parametrized ones
- **when** the «grouping» pass runs and the «report» orders its result
- **then** the «report» lists them in the order the file declares

## ✓ Same-named «parametrized scenarios» on different test functions stay apart
`tests/unit/grouping/test_grouping.py::test_group_parametrized_distinct_functions_same_name_do_not_group` · parametrization

- **given** two test functions whose «cases» share one name
- **when** the «grouping» pass runs
- **then** each function keeps its own «scenario» and «parameter table»

## ✓ A grouped «scenario» names its test, and each «case» its «case ID» and «node ID»
`tests/unit/grouping/test_grouping.py::test_a_grouped_scenarios_id_has_no_case` · parametrization, spec/language-neutral-schema

- **given** two «cases» of t::x, touching-edges and apart, which «group» into one «scenario»
- **when** they are grouped
- **then** the grouped «scenario» is named t::x, without either «case ID», and names no case of its own
- **then** each «case» keeps its «case ID» and its «node ID»

## ✓ The grouped tree comes from the first passed «case»
`tests/unit/grouping/test_grouping.py::test_baseline_is_the_first_passed_case_not_the_first_case` · parametrization

- **given** a skipped first «case» and a second one that ran
- **when** the «cases» are «grouped»
- **then** the tree is the one the passed «case» recorded

## ✓ A plain-str «narration» that varies across «cases» is refused
`tests/unit/grouping/test_grouping.py::test_a_varying_str_narration_raises_rule_one` · parametrization, validation

- **given** two «cases» whose text differs but records no parts
- **when** the «cases» are «grouped»
- **then** the grouping is refused
- **then** the error names the test, the missing parts and the t-string fix
- **then** it names the «case» whose values were baked in, and the per-case opt-out

## ✓ A narrated value that varies becomes a derived «parameter table» column
`tests/unit/grouping/test_grouping.py::test_a_varying_bare_name_interpolation_becomes_a_derived_column` · parametrization

- **given** two «cases» narrating a value that differs
- **when** «templatizing» walks the «cases»
- **then** the value becomes a derived column beside the parametrize one
- **then** the «step» keeps a placeholder pointing at that column
- **then** the placeholder keeps the format spec and conversion it narrated

## ✓ A narrated value that is the same in every «case» stays inline as a «value highlight»
`tests/unit/grouping/test_grouping.py::test_a_constant_interpolation_stays_inline_and_makes_no_column` · parametrization

- **given** two «cases» narrating the same value
- **when** «templatizing» walks the «cases»
- **then** the «parameter table» gains no column for it
- **then** the «step» keeps the value inline, as a «value highlight»

## ✓ A varying interpolation that is not a bare name is refused
`tests/unit/grouping/test_grouping.py::test_a_varying_compound_interpolation_raises_rule_two` · diagnostics, parametrization, validation

- **given** two «cases» narrating a computed expression
- **when** the «cases» are «grouped»
- **then** the grouping is refused
- **then** the error quotes the expression and shows the bind-a-local fix

## ✓ A varying expression in a then is refused with the fix of an expected-outcome column
`tests/unit/grouping/test_grouping.py::test_rule_two_in_a_then_offers_an_expected_outcome_column` · diagnostics, parametrization, validation

- **given** two «cases» whose then narrates an outcome derived from an input
- **when** the «cases» are «grouped»
- **then** the grouping is refused
- **then** the error first suggests parametrizing the expected outcome

## ✓ A «parameter table» cell reads the way the «scenario title» formats it
`tests/unit/grouping/test_grouping.py::test_a_scenario_title_format_spec_reaches_its_cell` · parametrization

- **given** a «scenario title» formatting its parameter
- **when** the «cases» are «grouped»
- **then** the cells carry the formatting the title declared

## ✓ A «scenario title» formatting a parameter unlike a «step» gets its own column
`tests/unit/grouping/test_grouping.py::test_a_scenario_title_disagreeing_with_a_step_gets_its_own_column` · parametrization

- **given** a title formatting the parameter and a step reading it plainly
- **when** the «cases» are «grouped»
- **then** the title points at a column holding what it renders
- **then** the title renders the disambiguated token, text and parts agreeing

## ✓ A «step» formatting a parameter unlike the «scenario title» gets its own column
`tests/unit/grouping/test_grouping.py::test_a_step_slot_disagreeing_with_the_title_gets_its_own_column` · parametrization

- **given** a step formatting the parameter and a title reading it plainly
- **when** the «cases» are «grouped»
- **then** the step points at a column holding what it renders
- **then** the step renders the disambiguated token, text and parts agreeing

## ✓ A «step» whose narrated value differs from its parameter column is refused
`tests/unit/grouping/test_grouping.py::test_a_rebound_parametrize_name_raises_rule_three` · parametrization, validation

- **given** two «cases» narrating a value their column lacks
- **when** the «cases» are «grouped»
- **then** the grouping is refused
- **then** the error names the column and what the case actually narrated

## ✓ A «term ref» whose display differs between «cases» is refused
`tests/unit/grouping/test_grouping.py::test_a_varying_term_ref_display_raises_rule_four` · parametrization, validation

- **given** two «cases» whose «term ref» reads differently
- **when** the «cases» are «grouped»
- **then** the grouping is refused
- **then** the error names the «term ref» and the split-it-out fix

## ✓ A «term ref» whose display varies is refused even when a parametrize value binds it
`tests/unit/grouping/test_grouping.py::test_a_param_bound_term_ref_that_varies_raises_rule_four` · parametrization, validation

- **given** two «cases» whose «term ref» is the parameter itself
- **when** the «cases» are «grouped»
- **then** the grouping is refused
- **then** the error points at the per-case «scenario» opt-out

## ✓ A «parameter table» orders its columns the way the «narration» first shows them
`tests/unit/grouping/test_grouping.py::test_a_parameter_table_orders_its_columns_by_first_narration` · parametrization

- **given** two «cases» whose given attaches a varying log and whose later step narrates the parameter
- **when** «templatizing» walks the «cases»
- **then** the given's «attachment» column comes first
- **then** each «case» row follows the same order

## ✓ An «attachment» whose payload varies becomes an «attachment» column
`tests/unit/grouping/test_grouping.py::test_a_varying_attachment_becomes_a_column_and_leaves_a_content_less_badge` · parametrization

- **given** two «cases» attaching a label with differing payloads
- **when** «templatizing» walks the «cases»
- **then** the payload moves into an «attachment» column
- **then** the «step» keeps a content-less badge pointing at it

## ✓ A «step» whose set of «attachment» labels differs between «cases» is refused
`tests/unit/grouping/test_grouping.py::test_a_label_present_in_one_case_only_raises_rule_five` · parametrization, validation

- **given** an «attachment» label only one «case» attaches
- **when** the «cases» are «grouped»
- **then** the grouping is refused
- **then** the error names the label, the case, and asks for a constant one

## ✓ A «parameter table» cell holds the text the «step» pointing at it narrated
`tests/unit/grouping/test_grouping.py::test_a_formatted_param_cell_holds_the_text_the_step_narrated` · parametrization

- **given** two «cases» narrating a parameter with a format spec
- **when** «grouping» builds the «parameter table»
- **then** each cell carries the formatted text, under one column
- **then** the step keeps its placeholder, which that cell substitutes into

## ✓ «Cases» that narrate different «steps» are refused rather than «grouped»
`tests/unit/grouping/test_grouping.py::test_divergent_step_structure_refuses_the_merge` · parametrization, validation

- **given** two «cases» whose «step» trees differ
- **when** the «cases» are «grouped»
- **then** the grouping is refused
- **then** the error names the divergence and the opt-out that answers it

## ✓ A failed «case» must narrate the «steps» it shares with the passed ones the same way
`tests/unit/grouping/test_grouping.py::test_a_failed_case_with_recorded_steps_must_narrate_the_baseline` · parametrization, validation

- **given** two «cases» whose «step» texts differ
- **when** the «cases» are «grouped»
- **then** the grouping is refused
- **then** the error names the failed case and its difference from the baseline

## ✓ A failed «case» that stops early or takes another path still «groups» · 2 cases
`tests/unit/grouping/test_grouping.py::test_a_failed_case_is_not_held_to_steps_it_does_not_share` · parametrization, validation

- **given** a passed «case» that loads its items, then checks it is hot
- **given** a failed «case» that loads its items, then {retries instead of checking it is hot / stops}
    - 📎 failed steps — *see parameter table*
- **when** the «cases» are «grouped»
- **then** they make one scenario, with a row for each case

| case ID | retries | failed steps |
|---|---|---|
| stops-early | false | `when 4 items load` |
| parts-from-the-baseline | true | failed steps |

- **parts-from-the-baseline** — failed steps:
    ```
    when 4 items load
    when it retries
    ```

## ✓ A failed «case» shows its own values and «attachments» in the «parameter table»
`tests/unit/grouping/test_grouping.py::test_a_failed_case_shows_its_own_values_and_attachments` · parametrization

- **given** a passed «case» that costs 2.0 and a failed one that costs 9.9, each attaching its receipt
- **when** the «cases» are «grouped»
- **then** the price and the receipt each point at a column
- **then** each row holds what its «case» narrated and attached

## ✓ A «scenario title» over a glossary term parameter points at its «parameter table» column
`tests/unit/grouping/test_grouping.py::test_a_title_slot_over_a_term_instance_points_at_its_cell` · parametrization

- **given** a «scenario title» over a parameter bound to a glossary term instance
- **when** the «cases» are «grouped»
- **then** the «parameter table» holds the term displays alone
- **then** the title points at that column

## ✓ «Steps» that word one Boolean with different «boolean phrases» share its «parameter table» column
`tests/unit/grouping/test_grouping.py::test_slots_with_different_phrases_share_the_param_column` · spec/boolean-phrases

- **given** two «steps» wording `pinned` with different phrases
- **when** «templatizing» walks the «cases»
- **then** the table holds one column, with the Booleans
- **then** both «steps» point at that column

## ✓ A varying local worded with «boolean phrases» becomes a derived column of Booleans
`tests/unit/grouping/test_grouping.py::test_a_varying_boolean_local_becomes_a_derived_column_of_booleans` · spec/boolean-phrases

- **given** two «cases» that word a local `flag` as "on" and "off"
- **when** «templatizing» walks the «cases»
- **then** the local gets a derived column beside the parametrize one
- **then** that column holds the Boolean behind each phrase
- **then** the «step» shows both phrases

## ✓ «Steps» that word one varying local with different «boolean phrases» share its derived column
`tests/unit/grouping/test_grouping.py::test_slots_wording_one_varying_local_share_its_derived_column` · spec/boolean-phrases

- **given** two «steps» wording a local `flag` with different phrases
- **when** «templatizing» walks the «cases»
- **then** the table holds one derived column, with the Booleans
- **then** each «step» still shows its own phrases

## ✓ A per-case «scenario title» is recorded as authored and shown with its «case ID»
`tests/unit/grouping/test_percase.py::test_a_per_case_title_is_authored_and_shown_with_its_case_id` · parametrization, spec/language-neutral-schema

- **given** a «parametrized scenario» titled "Split" that declines the «grouping», with the case ID a*b*c
- **when** its «case» becomes a «scenario» of its own
- **then** its title is recorded as "Split", and its case ID as a*b*c
- **then** the title shows as "Split \[a*b*c\]", the case ID a value part whose asterisks are not read as emphasis

## ✓ A per-case «scenario title» shows a value plainly where its format does not fit
`tests/unit/grouping/test_percase.py::test_a_title_format_a_value_refuses_leaves_it_plain` · parametrization

- **given** a «parametrized scenario» titled "costs {case.price:.2f}" that declines the «grouping», over 1.5 and "free"
- **when** each «case» becomes a «scenario» of its own
- **then** the first title reads "costs 1.50", the second "costs free"

## ✓ «Narration lint» flags a «step» whose body does nothing
`tests/unit/lint/test_ast_rules.py::test_empty_step_fires_on_pass_only_body`

- **given** a given «step» whose body is only `pass`
    - 📎 step body:
        ```
        def test_a():
            with given('a value'):
                pass
        ```
- **when** the AST «lint rules» parse that source
- **then** an empty-step «lint finding» points at the «step» line
- **then** its «severity» is error

## ✓ «Narration lint» flags a then «step» that checks nothing
`tests/unit/lint/test_ast_rules.py::test_then_without_check_fires`

- **given** a then «step» whose body only calls
    - 📎 step body:
        ```
        def test_a():
            with then('it is one'):
                x = compute()
                handlers[0](x)
        ```
- **when** the AST «lint rules» parse that source
- **then** a then-without-check «lint finding» reports the unchecked then

## ✓ «Narration lint» flags a then «step» that checks only on some runs
`tests/unit/lint/test_ast_rules.py::test_conditional_check_fires_on_assert_only_under_an_if`

- **given** a then «step» whose only assert sits under an `if`
    - 📎 step body:
        ```
        def test_a():
            with then('a cached entry points at its record'):
                if 'index' in entry:
                    assert records[entry['index']] == expected
        ```
- **when** the AST «lint rules» parse that source
- **then** a conditional-check «lint finding» reports the guarded then
- **then** its «severity» is warn

## ✓ «Narration lint» flags an assert outside a then «step» · 3 cases
`tests/unit/lint/test_ast_rules.py::test_check_outside_then_flags_an_assert_only_outside_a_then`

- **given** a {phase} «step» whose body asserts
    - 📎 step body — *see parameter table*
- **when** the AST «lint rules» parse that source
- **then** the warn «lint findings» say {messages}

| phase | step body | messages |
|---|---|---|
| given | step body | \["assert inside given 'a stocked machine'"\] |
| when | step body | \["assert inside when 'a stocked machine'"\] |
| then | step body | \[\] |

- **given, \["assert inside given 'a stocked machine'"\]** — step body:
    ```
    def test_a():
        with given('a stocked machine'):
            machine = stock()
            assert machine['coffees'] > 0
    ```

- **when, \["assert inside when 'a stocked machine'"\]** — step body:
    ```
    def test_a():
        with when('a stocked machine'):
            machine = stock()
            assert machine['coffees'] > 0
    ```

- **then, \[\]** — step body:
    ```
    def test_a():
        with then('a stocked machine'):
            machine = stock()
            assert machine['coffees'] > 0
    ```

## ✓ «Narration lint» flags a then «step» that folds in the action
`tests/unit/lint/test_ast_rules.py::test_action_in_then_fires_when_no_when_exists`

- **given** a «scenario» with no when, acting inside its then
    - 📎 step body:
        ```
        def test_a():
            with given('a machine'):
                machine = stock()
            with then('it brews'):
                assert brew(machine) == 'coffee'
        ```
- **when** the AST «lint rules» parse that source
- **then** a warn «lint finding» points at the then and says no when acts

## ✓ «Narration lint» flags a «narration» interpolating a name the body never uses
`tests/unit/lint/test_ast_rules.py::test_unused_interpolation_fires_on_unused_bare_identifier`

- **given** a given «step» whose body never loads the name
    - 📎 step body:
        ```
        def test_a():
            with given(t'a {size} ml cup'):
                cup = make_cup()
        ```
- **when** the AST «lint rules» parse that source
- **then** a warn «lint finding» names the interpolation the body ignores

## ✓ «Narration lint» flags a passed «scenario» that skips a «phase»
`tests/unit/lint/test_runtime_rules.py::test_missing_phase_fires_on_passed_two_phase_scenario`

- **given** a passed «scenario» narrating only given and then
- **when** the runtime «lint rules» run
- **then** one missing-phase «lint finding» names the absent when and the «scenario» source
- **then** its «severity» is the catalog default, warn

## ✓ «Narration lint» flags a «tag» that duplicates a «term»
`tests/unit/lint/test_runtime_rules.py::test_tag_shadows_term_fires_once_per_unique_tag`

- **given** a «glossary» defining one «term»
- **given** two scenarios carrying that word as a «tag»
- **when** the runtime «lint rules» run
- **then** a single warn «lint finding» names the «tag» and the «term» it shadows, counting the scenarios and naming one

## ✓ «Narration lint» flags a «term» referenced by no «scenario title», «step» or «story»
`tests/unit/lint/test_runtime_rules.py::test_dead_term_flags_unreferenced_term`

- **given** a «glossary» holding one unreferenced «term»
- **when** the runtime «lint rules» run over no scenarios and no stories
- **then** the «lint finding» names the unreferenced «term»
- **then** its «severity» is off — the rule is opt-in

## ✓ «Narration lint» counts a «term» named only in the second «clause» of a «sentence» as referenced
`tests/unit/lint/test_runtime_rules.py::test_dead_term_passes_term_referenced_only_by_a_second_clause`

- **given** a «story» whose one «sentence» names the «term» only in its second «clause»
- **when** the runtime «lint rules» run over that story
- **then** dead-term flags none of its terms

## ✓ «Narration lint» flags a bold span in a «term»'s definition that names no «term»
`tests/unit/lint/test_runtime_rules.py::test_unresolved_definition_ref_flags_a_bold_span_naming_no_term` · spec/definition-refs

- **given** a «glossary» whose Handle definition bolds a «term» and a word naming none
- **when** the runtime «lint rules» run
- **then** one «lint finding» names the bold word, not the «term»
- **then** its «severity» is warn by default

## ✓ The «narration lint» flags an «avoided word» in step text
`tests/unit/lint/test_runtime_rules.py::test_plain_text_finding` · spec/glossary-sections

- **given** a «glossary» where Guest avoids Customer
- **given** a «scenario» whose step text says Customer
- **when** the runtime «lint rules» run
- **then** the «lint finding» names the word and the step
- **then** its «severity» is warn by default

## ✓ A «report» value of the wrong JSON type is refused, not coerced
`tests/unit/model/test_serde.py::test_a_value_of_the_wrong_json_type_is_refused_not_coerced` · spec/report-schema-validation

- **given** a «report» dict whose duration is the string "5" and whose «case» says it has a custom ID with the string "false"
- **when** it is read
- **then** a `PytestGivenError` is raised
- **then** it names the duration's path as needing an integer
    - 📎 error:
        ```
        r.json is not a valid pytest-given report:
          scenarios.0.duration_ms: Input should be a valid integer
          scenarios.0.parameters.cases.0.custom_id: Input should be a valid boolean
        ```
- **then** it names the custom ID flag's path as needing a Boolean

## ✓ A malformed «report» is refused with the path and reason of each problem
`tests/unit/model/test_serde.py::test_a_malformed_report_lists_the_path_and_reason_of_each_problem` · spec/report-schema-validation

- **given** a «report» dict with an unknown scenario status and a misspelled key
- **when** it is read
- **then** a `PytestGivenError` is raised
- **then** the error names the file it read
    - 📎 error:
        ```
        r.json is not a valid pytest-given report:
          scenarios.0.status: Input should be 'passed', 'failed', 'error', 'skipped' or 'xfailed'
          scenarios.0.stauts: Unexpected keyword argument
        ```
- **then** it names the status's path and the statuses it allows
- **then** it names the misspelled key's path as unexpected
- **then** it links no Pydantic documentation

## ✓ The «glossary» view aggregates «instances» and «activity» forms
`tests/unit/model/test_term_refs.py::test_build_glossary_aggregations_collects_instances_and_forms`

- **given** a «report» whose «story» and «scenario» reference «instances» of an actor and a work object, and an «inflection»
    - 📎 Report data:
        ```
        {
          "$schema": "https://nwilbert.github.io/pytest-given/latest/schemas/report-v1.schema.json",
          "metadata": {
            "project": "project",
            "timestamp": "2026-01-01T00:00:00+00:00",
            "tools": [
              {
                "role": "language",
                "name": "Python",
                "version": "3.14.0"
              },
              {
                "role": "runner",
                "name": "pytest",
                "version": "9.0.0"
              },
              {
                "role": "recorder",
                "name": "pytest-given",
                "version": "0.1.0"
              }
            ],
            "commit_sha": null,
            "title": null,
            "report_url": null,
            "kind": "report",
            "schema_version": 1
          },
          "scenarios": [
            {
              "id": "t",
              "narration": {
                "text": "s",
                "parts": []
              },
              "suite": [
                "m"
              ],
              "case_identity": null,
              "slug": "t",
              "tags": [],
              "status": "passed",
              "duration_ms": 0,
              "steps": [
                {
                  "phase": "when",
                  "narration": {
                    "text": "x",
                    "parts": [
                      {
                        "term_id": "guest",
                        "display": "Alice"
                      },
                      {
                        "term_id": "search",
                        "display": "searches"
                      },
                      {
                        "term_id": "room",
                        "display": "Deluxe Suite"
                      }
                    ]
                  },
                  "children": [],
                  "attachments": [],
                  "pins": null,
                  "fixture_name": null
                }
              ],
              "parameters": null,
              "error": null,
              "reason": null,
              "source": null,
              "story_ids": [
                "book"
              ],
              "pins": null
            }
          ],
          "glossary": {
            "terms": [
              {
                "id": "guest",
                "kind": "actor",
                "canonical": "Guest",
                "definition": null,
                "source": null,
                "section": null,
                "avoid": []
              },
              {
                "id": "room",
                "kind": "object",
                "canonical": "Room",
                "definition": null,
                "source": null,
                "section": null,
                "avoid": []
              },
              {
                "id": "search",
                "kind": "activity",
                "canonical": "search",
                "definition": null,
                "source": null,
                "section": null,
                "avoid": []
              }
            ]
          },
          "stories": [
            {
              "id": "book",
              "title": "Book",
              "sentences": [
                {
                  "id": 1,
                  "clauses": [
                    {
                      "parts": [
                        {
                          "term_id": "guest",
                          "display": "Alice"
                        },
                        {
                          "term_id": "search",
                          "display": "searches for"
                        },
                        {
                          "term_id": "room",
                          "display": "Deluxe Suite"
                        }
                      ]
                    }
                  ],
                  "name": null
                }
              ],
              "source": null
            }
          ]
        }
        ```
- **when** the «glossary» aggregations are built
- **then** the actor and the work object collect their «instances»
- **then** the activity collects its «inflection» but not its canonical form

## ✓ «Terms» referenced by a «sentence» record the «story»
`tests/unit/model/test_term_refs.py::test_build_glossary_aggregations_records_story_refs_via_sentences`

- **given** a «story» whose «sentence» references an actor and an activity
- **when** the «glossary» aggregations are built
- **then** the actor and the activity each list that «story»

## ✓ A «story» referencing a «term» twice lists it once
`tests/unit/model/test_term_refs.py::test_repeated_references_within_one_story_are_recorded_once`

- **given** a «story» whose two «sentences» repeat the same «term» and the same «inflection»
- **when** the «glossary» aggregations are built
- **then** the «story» and the «inflection» appear once each

## ✓ A canonical reference to an actor or work object is not an «instance», whatever its case
`tests/unit/model/test_term_refs.py::test_build_glossary_aggregations_canonical_ref_is_not_an_instance`

- **given** a «story» sentence referencing an actor and a work object by canonical name, and a «step» referencing one in lowercase
- **when** the «glossary» aggregations are built
- **then** neither the actor nor the work object records an «instance»

## ✓ An «S-form» reference is the «term» itself, not an «instance» or an «inflection»
`tests/unit/model/test_term_refs.py::test_build_glossary_aggregations_s_form_ref_is_the_term_itself`

- **given** a «story» «sentence» referencing a work object and an activity by their «s-forms», each lowercase and capitalized
- **when** the «glossary» aggregations are built
- **then** the work object records no «instance» and the activity no «inflection»

## ✓ An «uncategorized» «term» records only its «story» ref
`tests/unit/model/test_term_refs.py::test_build_glossary_aggregations_uncategorized_term_records_only_story_ref`

- **given** an «uncategorized» «term» referenced by a «story» sentence
- **when** the «glossary» aggregations are built
- **then** the «term» lists the «story» but no «instance» and no «inflection»

## ✓ The «term» index maps each «term» to its «scenarios» once
`tests/unit/model/test_term_refs.py::test_build_term_scenario_index_dedups_and_includes_scenario_narration`

- **given** a «scenario» referencing one «term» in two steps and another in its name
- **when** the term-scenario index is built
- **then** each «term» maps to the scenario exactly once

## ✓ A «slug» is the file and test name, gaining a case or directories only to stay unique
`tests/unit/plugin/test_node_ids.py::test_a_slug_gains_a_case_or_directories_only_to_stay_unique` · spec/language-neutral-schema

- **given** two «per-case scenarios» of one test, a test beside them, and two tests named alike in two directories
- **when** the «slugs» are written
- **then** the test beside them is its file and test name, without test\_ and .py
- **then** each «per-case scenario» adds its «case ID»
- **then** the tests named alike each add their directory

## ✓ A «term» listed on a «delta report» shows how its «avoided words» changed
`tests/unit/report/delta/test_html_renderer.py::test_a_changed_term_marks_the_avoided_words_only_one_side_has` · delta, spec/delta-report

- **given** a before «glossary» whose Invoice avoids "Folio" and "Statement"
- **given** an after one that defines it otherwise and avoids "Folio" and "Slip"
- **when** the «delta report» lists the «term»
- **then** the before side marks "Statement" removed, and "Folio" not at all
- **then** the after side marks "Slip" added, and "Folio" not at all

## ✓ The Glossary search on a «delta report» finds a «term» by its name and its «avoided words»
`tests/unit/report/delta/test_html_renderer.py::test_the_glossary_search_matches_names_and_avoided_words_of_both_sides` · delta, spec/delta-report

- **given** a before «glossary» whose Guest avoids "Customer (too broad)", and an after one that defines it otherwise and avoids "Client"
- **when** the «delta report» is rendered
- **then** the search text of its card is the name and the «avoided words» of both sides, one per line and without the note

## ✓ A «sentence» references its «terms», whatever surface form they take
`tests/unit/report/test_coverage.py::test_sentence_term_refs_collects_term_ids_whatever_the_display`

- **given** a «sentence» written with an «instance» and an «inflection»
- **when** «coverage» collects the «sentence» references
- **then** they are the «term» ids alone; words contribute nothing

## ✓ A multi-clause «sentence» unions references across its «clauses»
`tests/unit/report/test_coverage.py::test_sentence_term_refs_unions_across_multi_clause_sentence`

- **given** a «sentence» with two «clauses»
- **when** «coverage» collects the «sentence» references
- **then** the «terms» of both clauses are present

## ✓ A «sentence» whose «clauses» start at different «actors» builds and is covered
`tests/unit/report/test_coverage.py::test_sentence_with_clauses_from_different_actors_is_covered`

- **given** a «sentence» of two «clauses»: a guest signs the register, and a clerk signs the register
- **given** a «step» naming both actors, the activity and the register
- **when** «coverage» is computed against the «story»
- **then** the «sentence» is covered

## ✓ A «step» references its «terms», whatever surface form they take
`tests/unit/report/test_coverage.py::test_step_term_refs_collects_term_ids_whatever_the_display`

- **given** a «step» naming an «instance» and an «inflection»
- **when** «coverage» collects the «step» references
- **then** they are the «term» ids alone

## ✓ An «instance» and its bare «term» cover each other
`tests/unit/report/test_coverage.py::test_compute_coverage_matches_instance_and_bare_term_both_ways`

- **given** a «sentence» naming a bare «actor»
- **given** the same «sentence» naming an «instance» of that actor
- **given** a «step» naming the «instance», and one naming the bare actor
- **when** «coverage» is computed for each pairing
- **then** the «instance» «step» covers the bare «sentence»
- **then** the bare «step» covers the «instance» «sentence»

## ✓ A «sentence» is covered by one «step» naming all its «terms», never by several «steps» together · 3 cases
`tests/unit/report/test_coverage.py::test_a_sentence_is_covered_by_one_step_never_by_several_together`

- **given** a «story» whose «sentence» names guest, search and room
- **given** a «scenario» whose «steps» name {steps_naming}
- **when** «coverage» is computed against the «story»
- **then** the «sentence» {is covered / is not covered}

| steps_naming | covered |
|---|---|
| \[\['guest', 'search', 'room'\]\] | true |
| \[\['guest', 'search'\], \['room'\]\] | false |
| \[\['guest'\], \['guest', 'search', 'room'\]\] | true |

## ✓ Promoting a bare word to an «activity» ref drops «coverage» from a «step» that matched
`tests/unit/report/test_coverage.py::test_compute_coverage_lost_when_sentence_gains_a_term`

- **given** a «step» naming two «term refs»
- **given** the same «sentence» with that middle slot a bare word, then an «activity» ref
- **when** «coverage» is computed against each «story»
- **then** the two-ref «sentence» is covered
- **then** the widened «sentence» is no longer covered

## ✓ A «pin» on a «step» or its «scenario» replaces narration matching · 6 cases
`tests/unit/report/test_coverage.py::test_narration_matching_runs_only_where_nothing_pins`

- **given** a scenario with pins={scenario_pins}
- **given** a step matching sentence 1, with pins={step_pins}
- **when** «coverage» is computed against the «story»
- **then** the «scenario» covers the «sentences» {covered}

| case ID | scenario_pins | step_pins | covered |
|---|---|---|---|
| nothing-pinned | None | None | \[1\] |
| step-pinned | None | \[2\] | \[2\] |
| scenario-pinned | \[\] | None | \[\] |
| both-pinned | \[\] | \[2\] | \[2\] |
| scenario-pins-elsewhere | \[2\] | None | \[2\] |
| scenario-and-step-pinned | \[1\] | \[2\] | \[1, 2\] |

## ✓ A «sentence» is «coverage»-eligible only with two distinct «terms» · 4 cases
`tests/unit/report/test_coverage.py::test_coverage_eligibility_needs_two_distinct_terms`

- **given** a «sentence» referencing the «terms» {term_ids}
- **when** its «coverage» eligibility is checked
- **then** it {is eligible / is not eligible}

| term_ids | eligible |
|---|---|
| \['guest', 'room'\] | true |
| \['guest', 'guest'\] | false |
| \['guest'\] | false |
| \[\] | false |

## ✓ A nested «step» covers a «sentence» like a top-level one
`tests/unit/report/test_coverage.py::test_compute_coverage_nested_steps_are_walked`

- **given** a «story» with one canonical «sentence»
- **given** the covering «term refs» in a nested child «step»
- **when** «coverage» is computed against the «story»
- **then** the nested «step» still counts and the «sentence» is covered

## ✓ The Glossary tab renders each «definition ref» as a «term ref» to the «term» it names
`tests/unit/report/test_html_renderer.py::test_the_glossary_tab_renders_each_definition_ref_as_a_term_ref` · spec/definition-refs

- **given** a «glossary» whose Step definition bolds Phase, attachments, Steps itself and a word naming no «term»
- **when** the Glossary tab renders the Step definition
    - 📎 definition:
        ```
        A unit in one <span class="term-ref-actor term-ref--link has-term-tip" data-term-id="phase">Phase</span>. <strong>Steps</strong> nest, may carry <span class="term-ref-actor term-ref--link has-term-tip" data-term-id="attachment">attachments</span> and name a <strong>sentence handle</strong>, <em>phase</em> or <strong><code>.l</code></strong>.
        ```
- **then** Phase and attachments are «term refs», in the words its author wrote, and neither Steps nor the other bold word links anywhere

## ✓ «Parameter coloring» ties each placeholder to its column header
`tests/unit/report/test_html_renderer.py::test_render_parametrized_step_with_structured_narration` · parametrization

- **given** a «report» holding a «parametrized scenario» with a «parameter table» of the columns euros and expect
- **when** the «renderer» renders the HTML page
- **then** the grouped step shows its placeholder, keyed to the euros column
- **then** each column header carries its own column key

## ✓ A «suite» renders as a tree of its own segments, never split
`tests/unit/report/test_html_renderer.py::test_suite_renders_as_tree_without_splitting` · spec/language-neutral-schema

- **given** a «scenario» whose «suite» names a folder, a file whose name holds dots, and a describe block
- **when** the page data is built
- **then** it carries exactly those three segments, joined by › in its text

## ✓ A «report» without «scenarios» leaves out the Scenarios tab and opens on its «glossary»
`tests/unit/report/test_html_renderer.py::test_a_report_without_scenarios_opens_on_its_glossary`

- **given** a «report» with «terms» and no «scenarios»
- **when** it is rendered as HTML
- **then** the «glossary» is its only view

## ✓ The «renderer» treats a «parameter table» column narrated with !r or !a as a repr column · 4 cases
`tests/unit/report/test_html_renderer.py::test_a_column_narrated_with_r_or_a_is_a_repr_column` · parametrization

- **given** a step whose placeholder has the conversion {conversion}
- **when** the «renderer» picks the repr columns
- **then** the column {is one of them / is not one of them}

| conversion | repr_column |
|---|---|
| 'r' | true |
| 'a' | true |
| 's' | false |
| None | false |

## ✓ Writing a «report» again removes the images it no longer names, and no other file
`tests/unit/report/test_images.py::test_an_image_the_document_no_longer_names_is_removed` · spec/image-attachments

- **given** an HTML «report» with an image in its folder
- **given** a `notes.txt` someone put beside the image
- **when** the «report» is written again with another image
- **then** the folder holds the new image and `notes.txt`

## ✓ A passed «scenario» renders as a checked heading with «step» bullets
`tests/unit/report/test_md_renderer.py::test_passed_scenario_heading_and_steps`

- **given** a «report» holding a passed «scenario» with three steps
- **when** the Markdown «report» is rendered
- **then** the heading is checked and each «step» is a phase bullet
    - 📎 Rendered Markdown:
        ```
        # proj

        ## ✓ Buy coffee
        `tests/t.py::test_buy` · billing, happy-path

        - **given** a machine
        - **when** I insert \$2
        - **then** I get a coffee
        ```

## ✓ A line break in a «scenario title» or «step» reads as a space in the Markdown «report»
`tests/unit/report/test_md_renderer.py::test_a_newline_in_a_title_or_step_reads_as_a_space`

- **given** a «scenario» whose title, and a value in its «step», break across lines
- **when** the Markdown «report» is rendered
    - 📎 Rendered Markdown:
        ```
        # proj

        ## ✓ line one line two
        `tests/t.py::test_x`

        - **when** act one act two
        ```
- **then** the heading reads on one line
- **then** so does the «step» bullet

## ✓ Structured «narration» renders «terms», values and placeholders
`tests/unit/report/test_md_renderer.py::test_narration_parts_resolve_terms_and_values`

- **given** a «step» whose «narration» carries a «term ref», a value and a placeholder
- **when** the Markdown «report» is rendered
- **then** the «term ref» renders in guillemets, the value verbatim and the placeholder in braces
    - 📎 Rendered Markdown:
        ```
        # proj

        ## ✓ ignored
        `tests/t.py::test_parts`

        - **when** a «Guest»42{amount}
        ```

## ✓ A «parametrized scenario» renders its «parameter table»
`tests/unit/report/test_md_renderer.py::test_parametrized_scenario_renders_table` · parametrization

- **given** a «parametrized scenario» with a two-«case» «parameter table»
- **when** the Markdown «report» is rendered
- **then** the heading counts the cases and the «parameter table» lists each row
    - 📎 Rendered Markdown:
        ```
        # proj

        ## ✓ Pricing · 2 cases
        `tests/t.py::test_price`

        - **when** insert

        | euros | expect |
        |---|---|
        | 1 | false |
        | 2 | true |
        ```

## ✓ A Boolean cell prints true or false in the «parameter table»
`tests/unit/report/test_md_renderer.py::test_boolean_cell_prints_true_false_without_phrase` · parametrization, spec/language-neutral-schema

- **given** a «parameter table» with a Boolean column and a step whose placeholder words it by phrases
- **when** the Markdown «report» is rendered
- **then** the table prints true and false, and the step shows both phrases
    - 📎 Rendered Markdown:
        ```
        # proj

        ## ✓ Brewing · 2 cases
        `tests/t.py::test_brew`

        - **when** serve it {iced / hot}

        | iced |
        |---|
        | true |
        | false |
        ```

## ✓ The «parameter table» shows a status column only when its cases differ in status · 5 cases
`tests/unit/report/test_md_renderer.py::test_param_table_shows_status_column_only_when_case_statuses_differ` · parametrization

- **given** a «parameter table» whose first «case» is {first_status} and whose second is {second_status}
- **when** the Markdown «report» is rendered
- **then** the table header reads {header}
    - 📎 Rendered Markdown — *see parameter table*

| first_status | second_status | header | Rendered Markdown |
|---|---|---|---|
| passed | passed | \| coin \| | Rendered Markdown |
| skipped | skipped | \| coin \| | Rendered Markdown |
| failed | failed | \| coin \| | Rendered Markdown |
| passed | skipped | \| coin \| \| | Rendered Markdown |
| passed | failed | \| coin \| \| | Rendered Markdown |

- **passed, passed, \| coin \|** — Rendered Markdown:
    ```
    # proj

    ## ✓ Att · 2 cases
    `tests/t.py::test_att`

    - **when** act

    | coin |
    |---|
    | euro |
    | token |
    ```

- **skipped, skipped, \| coin \|** — Rendered Markdown:
    ```
    # proj

    ## ✓ Att · 2 cases
    `tests/t.py::test_att`

    - **when** act

    | coin |
    |---|
    | euro |
    | token |
    ```

- **failed, failed, \| coin \|** — Rendered Markdown:
    ```
    # proj

    ## ✓ Att · 2 cases
    `tests/t.py::test_att`

    - **when** act

    | coin |
    |---|
    | euro |
    | token |
    ```

- **passed, skipped, \| coin \| \|** — Rendered Markdown:
    ```
    # proj

    ## ✓ Att · 2 cases
    `tests/t.py::test_att`

    - **when** act

    | coin | |
    |---|---|
    | euro | ✓ |
    | token | ○ |
    ```

- **passed, failed, \| coin \| \|** — Rendered Markdown:
    ```
    # proj

    ## ✓ Att · 2 cases
    `tests/t.py::test_att`

    - **when** act

    | coin | |
    |---|---|
    | euro | ✓ |
    | token | ✗ |
    ```

## ✓ A failed «scenario» ends with a minimal error digest
`tests/unit/report/test_md_renderer.py::test_failing_scenario_renders_a_minimal_error`

- **given** a failed «scenario» carrying a two-line error and an internal frame
    - 📎 Error record:
        ```
        {
          "message": "ValueError: not sold out\nassert 1 == 0",
          "frames": [
            {
              "path": "/x/_pytest/runner.py",
              "line": 1,
              "func": "run",
              "code": "",
              "is_internal": true
            },
            {
              "path": "/x/tests/test_shop.py",
              "line": 88,
              "func": "test_sold_out",
              "code": "buy(m)",
              "is_internal": false
            }
          ],
          "error_tail": null,
          "causes": [],
          "further": []
        }
        ```
- **when** the Markdown «report» is rendered
- **then** the heading is crossed and the error follows the steps
    - 📎 Rendered Markdown:
        ```
        # proj

        ## ✗ Sold out
        `tests/t.py::test_sold_out`

        - **then** reports sold out

        > ValueError: not sold out
        > test_shop.py:88 in test_sold_out
        ```
- **then** only the first message line and the non-internal frame are quoted

## ✓ A multi-line «attachment» renders as a fenced block
`tests/unit/report/test_md_renderer.py::test_multiline_attachment_renders_fenced_block`

- **given** a «step» carrying a multi-line «attachment»
- **when** the Markdown «report» is rendered
- **then** the «attachment» content sits in an indented fence, not inline
    - 📎 Rendered Markdown:
        ````
        # proj

        ## ✓ Multi
        `tests/t.py::test_multiline`

        - **then** result
            - 📎 Doc:
                ```
                line1
                line2
                ```
        ````

## ✓ A skipped scenario shows its skip reason
`tests/unit/report/test_md_renderer.py::test_skipped_scenario_shows_reason`

- **given** a skipped «scenario» with a reason
- **when** the Markdown «report» is rendered
- **then** the heading is marked skipped and the reason follows the node ID
    - 📎 Rendered Markdown:
        ```
        # proj

        ## ○ Later · skipped
        `tests/t.py::test_skip` — reason: needs fixture data

        - **when** act
        ```

## ✓ The Markdown «report» lists further errors after a «scenario»'s error, in order
`tests/unit/report/test_md_renderer.py::test_further_errors_follow_the_first` · spec/language-neutral-schema

- **given** a failed «scenario» whose error lists two further errors
- **when** the Markdown «report» is rendered
- **then** the three errors follow one another, first to third
    - 📎 Rendered Markdown:
        ```
        # proj

        ## ✗ Soft checks
        `tests/t.py::test_soft`

        - **then** it checks

        > first miss
        >
        > second miss
        >
        > third miss
        ```

## ✓ Failure notes below a «parameter table» that would share a key add their row number
`tests/unit/report/test_md_renderer.py::test_notes_sharing_a_key_add_their_row`

- **given** three failed «cases»: one with the custom ID 11, one with no ID whose value is 11, and one with the ID 3
- **when** the Markdown «report» is rendered
    - 📎 Rendered Markdown:
        ```
        # proj

        ## ✓ Att · 3 cases
        `tests/t.py::test_att`

        - **when** act

        | case ID | hours |
        |---|---|
        | 11 | 5 |
        |  | 11 |
        | 3 | 3 |

        - **11 (row 1)** — failed:
            > clash

        - **11 (row 2)** — failed:
            > clash

        - **3** — failed:
            > clash
        ```
- **then** the two notes keyed 11 each add their row number
- **then** the note with a key of its own keeps it bare

## ✓ The Markdown «report» nests steps by four spaces
`tests/unit/report/test_md_renderer.py::test_nested_steps_and_attachments_indent_by_four_spaces` · spec/narrated-citations

- **given** a «step» with a child whose attachment is multi-line
- **when** the Markdown «report» is rendered
- **then** each level, its attachment and the attachment fence indent four more

## ✓ A «narrated citation»'s body is the scenario's Markdown narration without heading, anchor line or errors
`tests/unit/report/test_md_renderer.py::test_the_narration_body_leaves_out_heading_subtitle_and_errors` · spec/narrated-citations

- **given** a failed grouped «scenario» with a tag, a skip reason and a failed case
- **when** its narration body is taken
- **then** it holds the steps and the «parameter table» only
- **then** the full Markdown «report» contains it verbatim

## ✓ A written «report» names its JSON schema
`tests/unit/report/test_sinks.py::test_a_written_report_names_its_schema` · spec/report-schema-validation

- **given** a «report» with one story
- **when** the JSON sink writes the «report»
- **then** `$schema` is its first key
- **then** it names the schema the documentation site publishes

## ✓ A «source link» config value resolves to its template · 6 cases
`tests/unit/report/test_source_link.py::test_a_source_link_config_value_resolves_to_its_template`

- **given** the «source link» config set to {value}
- **when** the config value is resolved
- **then** the template is {template}

| value | template |
|---|---|
| vscode | vscode://file/{path}:{line} |
| cursor | cursor://file/{path}:{line} |
| zed | zed://file/{path}:{line} |
| pycharm | pycharm://open?file={path}\&line={line} |
| https://github.com/o/r/blob/{sha}/{relpath}#L{line} | https://github.com/o/r/blob/{sha}/{relpath}#L{line} |
| none | None |

## ✓ An unknown preset name is refused, with the valid ones listed
`tests/unit/report/test_source_link.py::test_resolve_template_unknown_preset_raises` · diagnostics, validation

- **given** a bareword that is neither a known preset nor a template
- **when** the config value is resolved
- **then** the value is refused
- **then** the error names the offender and lists every valid preset

## ✓ The github preset prefers `GITHUB_REPOSITORY` over the git remote
`tests/unit/report/test_source_link.py::test_resolve_github_preset_env_beats_remote`

- **given** GITHUB_REPOSITORY naming one repository
- **given** an origin remote naming a different one
- **when** the github preset is resolved
- **then** the template points at the environment's repository

## ✓ The github preset derives org and repo from the git origin remote
`tests/unit/report/test_source_link.py::test_resolve_github_preset_from_https_remote`

- **given** no GITHUB_REPOSITORY, and an https origin remote
- **when** the github preset is resolved
- **then** the blob-URL template names the remote's org and repo

## ✓ The github preset refuses a remote that is not on GitHub
`tests/unit/report/test_source_link.py::test_resolve_github_preset_non_github_remote_raises` · diagnostics

- **given** no GITHUB_REPOSITORY, and an origin remote on another host
- **when** the github preset is resolved
- **then** the preset is refused
- **then** the error points at the env var and the raw-template escape hatch

## ✓ A «sentence» with fewer than two «terms» reads as untracked until a «pin» covers it · 2 cases
`tests/unit/report/test_story_view.py::test_an_under_anchored_sentence_reads_as_untracked_until_pinned`

- **given** a «story» whose only «sentence» names a single «term»
- **given** a «scenario» whose «step» narrates that «term», and {carries a / carries no} «pin» for the «sentence»
- **when** the story rollups are built
- **then** it {reads as untracked / stays tracked}

| pinned | untracked |
|---|---|
| false | true |
| true | false |

## ✓ A «scenario» bound to two «stories» is listed under each
`tests/unit/report/test_story_view.py::test_build_story_rollups_lists_a_scenario_under_each_bound_story`

- **given** two «stories» each with a guest-search-room «sentence»
- **given** a «scenario» bound to both whose «step» names those terms
- **when** the story rollups are built
- **then** the «scenario» is listed under, and covers, both «stories»

## ✓ A «sentence» is labeled by the prose of its «clauses»
`tests/unit/report/test_story_view.py::test_build_sentence_labels_joins_parts_into_prose`

- **given** a «story» with a two-«clause» «sentence»
- **when** the «sentence» labels are built
- **then** the label gives the number, then reads as prose under a story-scoped key, with the «clause» texts joined

## ✓ A «scenario title»'s emphasis renders the same in every output
`tests/unit/report/test_title_spans.py::test_a_title_s_emphasis_renders_the_same_in_every_output` · spec/inline-markdown

- **given** a «scenario title» with a bold word and a code span
- **when** the HTML, the Markdown «report» and a «citation» show it
    - 📎 outputs:
        ```
        Books a <strong>suite</strong> with <code>late_checkout</code>
        ## ✓ Books a **suite** with `late_checkout`
        ✅ [Books a **suite** with `late_checkout`](https://example.org/report.html#scenario=t.py::test_book)
        ```
- **then** the HTML renders the word bold and the code as code
- **then** the Markdown keeps the same markers, so a viewer renders the same

## ✓ A span crossed by a «term ref» stays literal in every output
`tests/unit/report/test_title_spans.py::test_a_span_crossed_by_a_term_ref_stays_literal` · spec/inline-markdown

- **given** a «scenario title» whose `**` markers enclose a «term ref»
- **when** the HTML, the Markdown «report» and a «citation» show it
    - 📎 outputs:
        ```
        **Guest books**
        ## ✓ \*\*«Guest» books\*\*
        ✅ [\*\*Guest books\*\*](https://example.org/report.html#scenario=t.py::test_book)
        ```
- **then** the HTML shows both markers as written
- **then** the Markdown escapes them, so a viewer shows them as written
