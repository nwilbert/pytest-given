"""Write the current versions' JSON Schemas under `docs/site/schemas/`.

Run through `uv run nox -s schemas`. Never deletes an older version's file: the
site keeps serving the schema every report of that version names. Refuses to
change an existing file, which would make it describe JSON its version's
reports lack, unless `--same-contract` says the change keeps the contract
docs/site/json-schemas.md#versions promises.
"""

import json
import sys
from pathlib import Path
from typing import Literal

from pytest_given import model
from pytest_given.delta.document import DeltaDocument
from pytest_given.delta.schema import DELTA_SCHEMA_VERSION
from pytest_given.model.documents import Document, ReportDocument, json_schema

REPO = Path(__file__).parent.parent
SCHEMAS = REPO / 'docs' / 'site' / 'schemas'


def main(same_contract: bool) -> None:
    documents: list[tuple[Literal['report', 'delta'], int, type[Document]]] = [
        ('report', model.REPORT_SCHEMA_VERSION, ReportDocument),
        ('delta', DELTA_SCHEMA_VERSION, DeltaDocument),
    ]
    for kind, version, document in documents:
        path = SCHEMAS / model.schema_file_name(kind, version)
        shown = path.relative_to(REPO).as_posix()
        text = json.dumps(json_schema(document), indent=2) + '\n'
        if path.exists() and path.read_text(encoding='utf-8') == text:
            continue
        if path.exists() and not same_contract:
            sys.exit(
                f'{shown} would change: bump the {kind} schema version, or '
                'rerun with `-- --same-contract` if it keeps the contract '
                'docs/site/json-schemas.md#versions promises.'
            )
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding='utf-8', newline='\n')
        print(f'wrote {shown}')


if __name__ == '__main__':
    main(same_contract='--same-contract' in sys.argv[1:])
