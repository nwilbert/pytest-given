# Paragraph Glossary Example

## ✓ A member borrows an item for a loan
`examples/paragraph-glossary/test_paragraph_glossary.py::test_lend_an_item`

- **given** a «member» and an «item»
- **when** the library «lends» the «item»
- **then** the «loan» ends on its «due date»

## ✓ A renewal moves the due date later
`examples/paragraph-glossary/test_paragraph_glossary.py::test_renewal`

- **given** a «loan» of an «item»
- **when** the «member» asks for a «renewal»
- **then** the «due date» moves three weeks later

## ✓ A late return costs a fine
`examples/paragraph-glossary/test_paragraph_glossary.py::test_fine_for_late_return`

- **given** a «loan» that is past its «due date»
- **when** the «member» returns the «item» four days late
- **then** the «member» owes a «fine»

## ✓ A timely return costs no fine
`examples/paragraph-glossary/test_paragraph_glossary.py::test_no_fine_for_timely_return`

- **given** a «loan» that is not yet past its «due date»
- **when** the «member» returns the «item»
- **then** the «member» owes no «fine»
