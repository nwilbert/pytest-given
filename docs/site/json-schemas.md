# JSON schemas

## Report

The JSON report, which `--given-report report.json` writes, follows a published [JSON Schema](schemas/report-v1.schema.json). Every report names it under a top-level `$schema` key, so an editor can validate and complete the file. `metadata.kind` is `report`, where a delta's is `delta`. `metadata.schema_version` holds the report's version. pytest-given reads only reports of its own version. `pytest-given report`, `citations`, `coverage` and `delta` refuse any other with one line saying to regenerate it.

pytest-given also refuses a few reports the schema accepts, since JSON Schema cannot state the rule: two scenarios sharing a slug or a scenario identity, a parameter table repeating a case ID or column ID, a `param` column whose ID starts with `derived:` or `attachment:`, and a `report_url` holding a non-printable character or a host that does not parse, such as `https://[abc]/`. To check a report a recorder in another language wrote, render it with `pytest-given report`.

## Delta

The delta JSON, which `pytest-given delta` writes, follows a published [JSON Schema](schemas/delta-v1.schema.json) and names it under a top-level `$schema` key. `metadata.schema_version` holds the delta's version. `pytest-given delta` re-renders only a delta of its own version. It refuses another with one line saying to build it again from its two reports.

## Versions

Within a schema version, the JSON changes only by additions, such as a new optional field, type or enum value. Every report or delta an earlier pytest-given wrote in that version stays valid, and its schema file is updated in place. The file may also change in its descriptions, or to state a rule pytest-given already enforced when reading. An older pytest-given refuses a file that uses a later addition, so read a file with the pytest-given that wrote it or a newer one. Removing, renaming or requiring a field comes with a new schema version and a new file. Each `$schema` URL points at the latest documentation, which keeps serving the file of every version.
