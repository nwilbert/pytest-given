import copy

import pytest

from pytest_given.model import (
    Attachment,
    AttachmentRef,
    Narration,
    PytestGivenError,
    Step,
    iter_images,
    report_from_dict,
    report_to_dict,
    stored_name,
    with_image_paths,
)
from tests.unit.delta.builders import scn, step, table
from tests.unit.model.builders import image, report_attaching


@pytest.mark.parametrize(
    'path',
    [
        '',
        '/tmp/a.png',
        'C:/a.png',
        'c:a.png',
        r'shots\a.png',
        '..',
        '../a.png',
        'x/../a.png',
        'x/..',
    ],
)
def test_reading_refuses_a_path_outside_the_documents_directory(path):
    with pytest.raises(PytestGivenError, match='attachment path'):
        report_from_dict(report_to_dict(report_attaching(image(path=path))))


@pytest.mark.parametrize('sha256', ['', 'a' * 63, 'A' * 64, 'g' * 64, 'a' * 64 + '\n'])
def test_reading_refuses_a_malformed_sha256(sha256):
    with pytest.raises(PytestGivenError, match='sha256'):
        report_from_dict(report_to_dict(report_attaching(image(sha256=sha256))))


@pytest.mark.parametrize('path', ['a.png', 'shots/a..b.png', 'my shots/#1 100%.png'])
def test_a_relative_path_is_read_as_written(path):
    report = report_attaching(image(path=path))
    assert report_from_dict(report_to_dict(report)) == report


@pytest.mark.parametrize(
    ('content_type', 'name'),
    [
        ('image/png', 'ab.png'),
        ('image/jpeg', 'ab.jpg'),
        ('image/gif', 'ab.gif'),
        ('image/webp', 'ab.webp'),
        ('image/svg+xml', 'ab.svg'),
    ],
)
def test_a_stored_name_is_the_hash_and_the_formats_extension(content_type, name):
    assert stored_name(content_type, 'ab') == name


def test_new_image_paths_reach_steps_nested_steps_and_cells_only():
    text = Attachment('log', 'x')
    badge = AttachmentRef('shot', 'image/png', 'attachment:0')
    outer = step('given', 'a page', step('when', 'it loads'))
    outer.attachments = [image(path='a'), text, badge]
    outer.children[0].attachments = [image(path='b')]
    scenario = scn(
        't.py::test_a',
        'A page',
        outer,
        parameters=table(
            [('size', 'param'), ('shot', 'attachment')],
            ('1', ['1', image(path='c')]),
            ('2', ['2', None]),
            ('3', ['3', text]),
        ),
    )
    original = copy.deepcopy(scenario)

    rewritten = with_image_paths(scenario, lambda found: f'new/{found.path}')

    assert [found.path for found in iter_images(rewritten)] == [
        'new/a',
        'new/b',
        'new/c',
    ]
    assert rewritten.steps[0].attachments[1:] == [text, badge]
    assert rewritten.parameters.cases[2].values == ['3', text]
    assert scenario == original


def test_a_scenario_without_a_table_has_only_its_steps_images():
    scenario = scn('t.py::test_a', 'A page', Step('given', Narration('a page')))
    assert list(iter_images(scenario)) == []
    assert with_image_paths(scenario, lambda found: 'x') == scenario
