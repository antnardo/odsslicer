"""What points at cells follows them: after rows or columns of a sheet are
inserted or deleted, and after a sheet is renamed, every formula of the
document, every drawing and every range declared outside the cells still
points at the cells it did.

A structural edit of one sheet reaches the whole document - another sheet's
formula names it, a chart plots it - so the sweep has to start from the
document, not from the sheet. `_References` is that sweep: it hands the edit
(`edits`) to the formulas of the grid itself, to `_Drawings` and to
`_Ranges`. It also holds the check that comes before an edit: a chart that
cannot be read must refuse the edit before anything moves.

Nothing here is public (`__all__` is empty): the structural edits and
`ODSReader.rename_sheet` make a `_References`.
"""

from typing import TYPE_CHECKING

from odsslicer.edits import _Edit

if TYPE_CHECKING:
    from odsslicer.reader import ODSReader

__all__: list[str] = []


class _References:
    """What points at the cells of `reader`'s document, following an edit.
    A sheet of no document - `reader` None - has nothing to follow."""

    def __init__(self, reader: "ODSReader | None") -> None:
        self._reader = reader

    def read_first(self) -> None:
        """Parse the content of the document's charts, if not done yet,
        before a structural edit changes anything: a chart's part that is
        not well-formed raises `MalformedDocumentError` with the document as
        it was, rather than once the edit is halfway through (see
        `_Package.parse_objects`)."""
        if self._reader is not None:
            self._reader._package.parse_objects()

    def follow(self, edit: _Edit) -> None:
        """After `edit`, rewrite what points at the cells of the whole
        document - the edited sheet's formulas, any other sheet's that name
        it, charts (issue #15), names, validations, conditional formats,
        filters, pivot tables, print ranges - so that each still points at
        the cells it did. One full-document sweep per call - which is why
        `delete_rows` batches N rows into one call."""
        if self._reader is None:
            return
        for sheet in self._reader.sheets:
            for row in sheet.rows:
                for cell in row:
                    if cell._formula is None:
                        continue
                    followed = edit.formula(cell._formula, sheet.name)
                    if followed != cell._formula:
                        cell._write_formula(followed)
        self._reader._drawings.follow(edit)
        self._reader._ranges.follow(edit)
