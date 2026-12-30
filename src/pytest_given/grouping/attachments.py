"""Promoting a step's attachments: any whose payload varies becomes a column."""

from ..model import (
    AttachmentLabel,
    AttachmentPayload,
    AttachmentRef,
    CapturedStep,
    NodeId,
    StepAttachment,
    StepPath,
)
from .checks import check_attachment_labels
from .columns import ColumnBuilder

# One step's attachments grouped by label, in the order that case recorded
# them — what `_by_label` builds and the promotion walk pairs by.
type LabeledAttachments = dict[AttachmentLabel, list[AttachmentPayload]]


def templatize_attachments(
    step: CapturedStep, path: StepPath, builder: ColumnBuilder
) -> list[StepAttachment]:
    """Baseline attachments, with any whose payload varies promoted to a
    column.

    Paired **by label**, since position does not survive a case attaching the
    same labels in a different order. Same-label attachments pair by occurrence
    order.

    Rule 5 checks the label *set* only, so another case may attach a label more
    times than the baseline. Those extra occurrences get a column but no badge,
    since the baseline tree has no slot for them. Their columns follow that
    label's baseline occurrences, so column ids keep following the walk. A label
    that only a case that did not pass attaches is treated the same.
    """
    baseline = _by_label(step)
    others = {
        node_id: _by_label(case_step)
        for node_id, case_step in builder.group.steps_at(path).items()
    }
    check_attachment_labels(
        baseline.keys(),
        [
            (case, others[node_id].keys())
            for node_id, case in builder.group.passed.items()
        ],
        builder.group,
    )

    out: list[StepAttachment] = []
    seen: dict[AttachmentLabel, int] = {}
    for attachment in step.attachments:
        assert not isinstance(attachment, AttachmentRef), (
            'a recorded tree holds no refs'
        )
        occurrence = seen.get(attachment.label, 0)
        seen[attachment.label] = occurrence + 1
        out.append(_promote_occurrence(attachment, occurrence, others, builder))
        if occurrence == len(baseline[attachment.label]) - 1:
            _promote_extra_occurrences(attachment.label, baseline, others, builder)
    for label in dict.fromkeys(label for theirs in others.values() for label in theirs):
        if label not in baseline:
            _promote_extra_occurrences(label, baseline, others, builder)
    return out


def _by_label(step: CapturedStep) -> LabeledAttachments:
    """That step's attachments grouped by label, in the order it recorded them."""
    out: LabeledAttachments = {}
    for attachment in step.attachments:
        assert not isinstance(attachment, AttachmentRef), (
            'a recorded tree holds no refs'
        )
        out.setdefault(attachment.label, []).append(attachment)
    return out


def _promote_occurrence(
    attachment: AttachmentPayload,
    occurrence: int,
    others: dict[NodeId, LabeledAttachments],
    builder: ColumnBuilder,
) -> StepAttachment:
    """The baseline's `occurrence`-th attachment of `attachment.label`: stays
    inline when every case's occurrence is the same payload, otherwise promoted
    to a column with a content-less badge left in its place. One missing from a
    case that did not pass is no difference: it failed before it came to attach.
    """
    theirs = {
        node_id: _occurrence(by_label, attachment.label, occurrence)
        for node_id, by_label in others.items()
    }
    if all(
        other == attachment or (other is None and node_id not in builder.group.passed)
        for node_id, other in theirs.items()
    ):
        return attachment
    column = builder.new_column('attachment', attachment.label)
    for node_id, other in theirs.items():
        builder.set_cell(column.id, node_id, other)
    return AttachmentRef(
        label=column.name,
        content_type=attachment.content_type,
        column_id=column.id,
    )


def _promote_extra_occurrences(
    label: AttachmentLabel,
    baseline: LabeledAttachments,
    others: dict[NodeId, LabeledAttachments],
    builder: ColumnBuilder,
) -> None:
    """Occurrences of `label` past the baseline's own count: one column each,
    with the baseline's cell left `None`."""
    for occurrence in range(len(baseline.get(label, [])), _max_count(label, others)):
        column = builder.new_column('attachment', label)
        for node_id, by_label in others.items():
            builder.set_cell(
                column.id, node_id, _occurrence(by_label, label, occurrence)
            )


def _max_count(label: AttachmentLabel, others: dict[NodeId, LabeledAttachments]) -> int:
    """The greatest number of times any case attaches `label`."""
    return max(
        (len(by_label.get(label, [])) for by_label in others.values()), default=0
    )


def _occurrence(
    by_label: LabeledAttachments, label: AttachmentLabel, index: int
) -> AttachmentPayload | None:
    """That case's `index`-th attachment carrying `label`, or None when the case
    attached that label fewer times than `index` requires."""
    matching = by_label.get(label, [])
    return matching[index] if index < len(matching) else None
