# Coffee Shop Example

## ✓ Buying a coffee takes one from the machine
`examples/coffeeshop/test_coffeeshop.py::test_buy_coffee` · checkout

- **given** a coffee machine with 10 coffees
- **when** I buy a coffee
- **then** the machine has 9 coffees left
    - 📎 Machine state:
        ```
        {
          "coffees": 9,
          "price": 2,
          "water_ml": 1000
        }
        ```

## ✓ Plain text attachment
`examples/coffeeshop/test_coffeeshop.py::test_text_attachment`

- **given** a coffee machine with 10 coffees
- **given** a printed receipt
    - 📎 Receipt:
        ```
        Coffee x1     $2.00
        ----------------
        Total:        $2.00
        ```
- **when** the total line is read back
- **then** it shows the \$2.00 total

## ✓ Image attachment
`examples/coffeeshop/test_coffeeshop.py::test_image_attachment`

- **given** a coffee machine with 10 coffees
- **when** the machine shows its idle screen
    - 📎 ![Display](coffeeshop.md.attachments/326b1ea7890f31e9a9c04ede2d8470271cbe0144400084921c174a99717698b3.png)
- **then** it offers a coffee for \$2

## ✓ Generator fixture with `yield` and *teardown*
`examples/coffeeshop/test_coffeeshop.py::test_generator_fixture`

- **given** a database connection
- **when** I run a query
- **then** the connection is **open** and the query was logged

## ⊗ Parametrized test (renders as a parameter table) · 4 cases
`examples/coffeeshop/test_coffeeshop.py::test_pricing` · pricing — expected to fail: happy-hour pricing not implemented yet

- **given** a coffee machine with 10 coffees
- **when** I insert \${euros}
- **then** the purchase {is allowed / is refused}

| case ID | euros | expect | |
|---|---|---|---|
| a-euro-short | 1 | false | ✓ |
| 2-True | 2 | true | ✓ |
| 3-True | 3 | true | ✓ |
| happy-hour | 1.5 | true | ⊗ expected failure: happy-hour pricing not implemented yet |

- **happy-hour** — expected failure:
    > assert False == True
    > test_coffeeshop.py:100 in test_pricing

## ✓ Parametrize value surfaced as a given (Annotated) · 2 cases
`examples/coffeeshop/test_coffeeshop.py::test_annotated_given_label`

- **given** a coffee machine with 10 coffees
- **given** an order for a {cup_size} ml cup
- **when** I brew the cup
- **then** the machine has one fewer coffee

| cup_size |
|---|
| 200 |
| 350 |

## ✓ T-string with a non-parametrize value (neutral highlight)
`examples/coffeeshop/test_coffeeshop.py::test_neutral_highlight`

- **given** a coffee machine with 10 coffees
- **given** I have some coins in hand
- **when** I insert \$5
- **then** the machine has 9 coffees left

## ✓ Brew {cup_size} ml (templated scenario title) · 2 cases
`examples/coffeeshop/test_coffeeshop.py::test_brew`

- **given** a coffee machine with 10 coffees
- **when** I brew a {cup_size} ml cup
- **then** the tank is down {cup_size} ml and the machine has one fewer coffee

| cup_size |
|---|
| 200 |
| 300 |

## ✓ Serve a 200 ml cup (one scenario per case) \[200\]
`examples/coffeeshop/test_coffeeshop.py::test_serve`

- **given** a coffee machine with 10 coffees
- **when** I order a 200 ml cup
- **then** the tank is down 200 ml and the machine has one fewer coffee

## ✓ Serve a 400 ml cup (one scenario per case) \[400\]
`examples/coffeeshop/test_coffeeshop.py::test_serve`

- **given** a coffee machine with 10 coffees
- **given** the barista reaches for a takeaway cup
- **when** I order a 400 ml cup
- **then** the tank is down 400 ml and the machine has one fewer coffee

## ✓ Brew a {flavor} coffee (per-case columns) · 2 cases
`examples/coffeeshop/test_coffeeshop.py::test_flavor_columns` · pricing

- **given** a coffee machine with 10 coffees
- **given** the machine is primed for {flavor}
    - 📎 brew log — *see parameter table*
- **when** I brew a {flavor} coffee
- **then** the drink costs {price} euros

| flavor | brew log | price |
|---|---|---|
| vanilla | brew log | 2 |
| mocha | brew log | 3 |

- **vanilla** — brew log:
    ```
    00:00  purge vanilla line, 40 ml at 92.8C
    00:04  dose 18.5 g, grind 12, hopper: vanilla
    00:09  pre-infuse at 3.0 bar for 4.0 s
    00:13  ramp to 9.0 bar
    00:27  stop at 36.0 g yield, ratio 1:1.95
    00:31  purge group head, vanilla residue cleared
    ```

- **mocha** — brew log:
    ```
    00:00  purge mocha line, 40 ml at 92.8C
    00:04  dose 18.5 g, grind 12, hopper: mocha
    00:09  pre-infuse at 3.0 bar for 4.0 s
    00:13  ramp to 9.0 bar
    00:27  stop at 36.0 g yield, ratio 1:1.95
    00:31  purge group head, mocha residue cleared
    ```

## ✓ Helper functions can record their own steps
`examples/coffeeshop/test_coffeeshop.py::test_buy_with_validation` · checkout, validation, ticket/CS-42

- **given** a coffee machine with 10 coffees
- **when** I insert \$2
    - **when** the coin is validated for \$2
    - **when** the balance is updated
- **then** the coin is accepted
- **then** a coffee is dispensed
    - **then** the machine state is consistent
        - 📎 Final state:
            ```
            {
              "coffees": 9,
              "price": 2,
              "water_ml": 1000
            }
            ```

## ✓ Top-level `given` block and deeply nested steps
`examples/coffeeshop/test_coffeeshop.py::test_complex_order` · checkout, loyalty, discounts, ticket/CS-7

- **given** a coffee machine with 10 coffees
- **given** a loyalty card with 5 points
- **when** I place a large order
    - **when** I select 3 coffees
    - **when** I apply loyalty discount
        - **when** the loyalty card is validated
        - **when** the discount is calculated
- **then** the order is processed correctly
    - **then** the coffee count is updated
    - **then** the loyalty points are deducted
        - **then** the remaining points are valid
            - 📎 Loyalty state:
                ```
                {
                  "points": 2
                }
                ```
- **then** the machine state is consistent
    - 📎 Final machine state:
        ```
        {
          "coffees": 7,
          "price": 2,
          "water_ml": 1000
        }
        ```

## ✓ An expected error, narrated as when + then (when_then)
`examples/coffeeshop/test_coffeeshop.py::test_sold_out_is_rejected` · checkout, validation, ticket/CS-42

- **given** a coffee machine with 10 coffees
- **given** a machine that has sold its last coffee
- **when** a customer tries to buy a coffee
- **then** the machine reports it is sold out

## ✓ Many tags (the report collapses them behind a +N pill)
`examples/coffeeshop/test_coffeeshop.py::test_discounted_purchase` · checkout, loyalty, discounts, pricing, inventory

- **given** a coffee machine with 10 coffees
- **given** a loyalty card good for a \$1 discount
- **when** I buy a coffee with the discount
- **then** I pay \$1
- **then** a coffee is dispensed

## ✗ Failure rendering (intentionally failing)
`examples/coffeeshop/test_coffeeshop.py::test_failing`

- **given** a coffee machine with 10 coffees
- **then** the machine has 20 coffees

> assert 10 == 20
> test_coffeeshop.py:290 in test_failing

## ⚠ Error rendering (fixture setup raises) · error
`examples/coffeeshop/test_coffeeshop.py::test_setup_error`

- **given** a coffee machine with 10 coffees
- **given** a grinder connected to the machine

> the grinder does not respond
> test_coffeeshop.py:296 in grinder

## ○ Skipped scenario rendering · skipped
`examples/coffeeshop/test_coffeeshop.py::test_skipped` — reason: demonstrates skipped status


## ⊗ Loyalty card earns a free coffee (planned feature) · expected failure
`examples/coffeeshop/test_coffeeshop.py::test_loyalty_card_free_coffee` · loyalty — expected to fail: loyalty cards not implemented yet

- **given** a coffee machine with 10 coffees
- **given** a loyalty card with nine stamps
- **when** I buy a coffee with the card

> the machine does not read loyalty cards yet
> test_coffeeshop.py:315 in pay_with_loyalty_card

## ○ All cases skipped · skipped
`examples/coffeeshop/test_coffeeshop.py::test_parametrized_all_skipped` — reason: awaiting fixture


| n |
|---|
| 1 |
| 2 |
