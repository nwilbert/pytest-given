# Table Glossary Example

## ✓ A guest booking an available room receives a confirmation
`examples/table-glossary/test_table_glossary.py::test_book_available_room`

- **given** the «room» is available
- **when** the «guest» «books» the «room»
- **then** the «guest» receives a «confirmation»
- **then** the «cancellation policy» applies to the «room»

## ✓ A guest cannot book an unavailable room
`examples/table-glossary/test_table_glossary.py::test_book_unavailable_room`

- **given** no «room» is available
- **when** the «guest» «books» a «room»
- **then** no «confirmation» is issued
