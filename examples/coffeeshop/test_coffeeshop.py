from pathlib import Path
from typing import Annotated

import pytest

from pytest_given import attach, case, given, scenario, then, when, when_then

TANK_ML = 1000


@pytest.fixture
@given('a coffee machine with 10 coffees')
def machine():
    return {'coffees': 10, 'price': 2, 'water_ml': TANK_ML}


def brew(machine, cup_size):
    """The machine under test: one coffee, drawing the cup's water from the tank."""
    if cup_size > machine['water_ml']:
        raise ValueError(f'not enough water for a {cup_size} ml cup')
    machine['water_ml'] -= cup_size
    machine['coffees'] -= 1


@pytest.fixture
@given('a database connection')
def db():
    conn = {'open': True, 'queries': []}
    yield conn
    conn['open'] = False


@scenario('Buying a coffee takes one from the machine', tags=['checkout'])
def test_buy_coffee(machine):
    with when('I buy a coffee'):
        machine['coffees'] -= 1
    with then('the machine has 9 coffees left'):
        assert machine['coffees'] == 9
        attach('Machine state', machine)


@scenario('Plain text attachment')
def test_text_attachment(machine):
    with given('a printed receipt'):
        receipt = 'Coffee x1     $2.00\n----------------\nTotal:        $2.00'
        attach('Receipt', receipt)
    with when('the total line is read back'):
        total_line = receipt.splitlines()[-1]
    with then('it shows the $2.00 total'):
        assert total_line == 'Total:        $2.00'


@scenario('Image attachment')
def test_image_attachment(machine):
    """A committed file, where a UI test would attach its own screenshot, so
    that the report stays the same on every run."""
    with when('the machine shows its idle screen'):
        screen = Path(__file__).with_name('display.png')
        attach('Display', screen)
    with then('it offers a coffee for $2'):
        assert screen.exists()
        assert machine['price'] == 2


@scenario('Generator fixture with `yield` and *teardown*')
def test_generator_fixture(db):
    with when('I run a query'):
        db['queries'].append('SELECT 1')
    with then('the connection is **open** and the query was logged'):
        assert db['open']
        assert db['queries'] == ['SELECT 1']


@scenario(
    'Parametrized test (renders as a parameter table)',
    tags=['pricing'],
)
@pytest.mark.parametrize(
    ('euros', 'expect'),
    [
        # Ids written for two cases lead the table with every case's id; the
        # other two keep the ids pytest generated.
        pytest.param(1, False, id='a-euro-short'),
        (2, True),
        (3, True),
        pytest.param(
            1.5,
            True,
            id='happy-hour',
            marks=pytest.mark.xfail(
                strict=True, reason='happy-hour pricing not implemented yet'
            ),
        ),
    ],
)
def test_pricing(machine, euros, expect):
    with when(t'I insert ${euros}'):
        purchase_allowed = euros >= machine['price']
    with then(t'the purchase {expect:is allowed|is refused}'):
        assert purchase_allowed == expect


@scenario('Parametrize value surfaced as a given (Annotated)')
@pytest.mark.parametrize('cup_size', [200, 350])
def test_annotated_given_label(
    machine,
    cup_size: Annotated[
        int, given(lambda cup_size: t'an order for a {cup_size} ml cup')
    ],
):
    with when('I brew the cup'):
        machine['coffees'] -= 1
    with then('the machine has one fewer coffee'):
        assert machine['coffees'] == 9


@scenario('T-string with a non-parametrize value (neutral highlight)')
def test_neutral_highlight(machine):
    with given('I have some coins in hand'):
        amount = 5
    with when(t'I insert ${amount}'):
        machine['credit'] = amount
        machine['coffees'] -= 1
    with then(t'the machine has {machine["coffees"]} coffees left'):
        assert machine['coffees'] == 9


@scenario(t'Brew {case.cup_size} ml (templated scenario title)')
@pytest.mark.parametrize('cup_size', [200, 300])
def test_brew(machine, cup_size):
    with when(t'I brew a {cup_size} ml cup'):
        brew(machine, cup_size)
    with then(t'the tank is down {cup_size} ml and the machine has one fewer coffee'):
        assert machine['water_ml'] == TANK_ML - cup_size
        assert machine['coffees'] == 9


@scenario(
    t'Serve a {case.cup_size} ml cup (one scenario per case)',
    group_parametrized=False,
)
@pytest.mark.parametrize('cup_size', [200, 400])
def test_serve(machine, cup_size):
    # The large cup needs a step the small one doesn't, so the cases have no
    # shared tree to merge into — hence group_parametrized=False.
    if cup_size > 300:
        with given('the barista reaches for a takeaway cup'):
            machine['takeaway'] = True
    with when(t'I order a {cup_size} ml cup'):
        brew(machine, cup_size)
    with then(t'the tank is down {cup_size} ml and the machine has one fewer coffee'):
        assert machine['water_ml'] == TANK_ML - cup_size
        assert machine['coffees'] == 9


@scenario(
    t'Brew a {case.flavor} coffee (per-case columns)',
    tags=['pricing'],
)
@pytest.mark.parametrize('flavor', ['vanilla', 'mocha'])
def test_flavor_columns(machine, flavor):
    with given(t'the machine is primed for {flavor}'):
        # A realistic payload: several lines, wider than the column it is
        # promoted into. The badge sits in the cell; the log opens full width
        # under the row.
        attach(
            'brew log',
            '\n'.join(
                [
                    f'00:00  purge {flavor} line, 40 ml at 92.8C',
                    f'00:04  dose 18.5 g, grind 12, hopper: {flavor}',
                    '00:09  pre-infuse at 3.0 bar for 4.0 s',
                    '00:13  ramp to 9.0 bar',
                    '00:27  stop at 36.0 g yield, ratio 1:1.95',
                    f'00:31  purge group head, {flavor} residue cleared',
                ]
            ),
        )
    with when(t'I brew a {flavor} coffee'):
        price = machine['price'] + (1 if flavor == 'mocha' else 0)
        machine['coffees'] -= 1
    with then(t'the drink costs {price} euros'):
        assert price >= machine['price']


@when(lambda amount: t'the coin is validated for ${amount}')
def validate_coin_step(machine, amount):
    return amount >= machine['price']


@when('the balance is updated')
def update_balance_step(machine, valid):
    if valid:
        machine['coffees'] -= 1


def validate_coin(machine, amount):
    valid = validate_coin_step(machine, amount)
    update_balance_step(machine, valid)
    return valid


@scenario(
    'Helper functions can record their own steps',
    tags=['checkout', 'validation', 'ticket/CS-42'],
)
def test_buy_with_validation(machine):
    with when('I insert $2'):
        result = validate_coin(machine, 2)
    with then('the coin is accepted'):
        assert result is True
    with then('a coffee is dispensed'):
        assert machine['coffees'] == 9
        with then('the machine state is consistent'):
            assert machine['price'] == 2
            attach('Final state', machine)


@scenario(
    'Top-level `given` block and deeply nested steps',
    tags=['checkout', 'loyalty', 'discounts', 'ticket/CS-7'],
)
def test_complex_order(machine):
    with given('a loyalty card with 5 points'):
        loyalty = {'points': 5}
    with when('I place a large order'):
        with when('I select 3 coffees'):
            order_count = 3
        with when('I apply loyalty discount'):
            with when('the loyalty card is validated'):
                if loyalty['points'] <= 0:
                    raise ValueError('no loyalty points')
            with when('the discount is calculated'):
                discount = min(loyalty['points'], order_count)
                loyalty['points'] -= discount
    with then('the order is processed correctly'):
        with then('the coffee count is updated'):
            machine['coffees'] -= order_count
            assert machine['coffees'] == 7
        with then('the loyalty points are deducted'):
            assert loyalty['points'] == 2
            with then('the remaining points are valid'):
                assert loyalty['points'] >= 0
                attach('Loyalty state', loyalty)
    with then('the machine state is consistent'):
        assert machine['price'] == 2
        attach('Final machine state', machine)


def buy_coffee(machine):
    if machine['coffees'] <= 0:
        raise ValueError('the machine is sold out')
    machine['coffees'] -= 1


@scenario(
    'An expected error, narrated as when + then (when_then)',
    tags=['checkout', 'validation', 'ticket/CS-42'],
)
def test_sold_out_is_rejected(machine):
    with given('a machine that has sold its last coffee'):
        machine['coffees'] = 0
    with (
        when_then(
            'a customer tries to buy a coffee',
            'the machine reports it is sold out',
        ),
        pytest.raises(ValueError, match='sold out'),
    ):
        buy_coffee(machine)


@scenario(
    'Many tags (the report collapses them behind a +N pill)',
    tags=['checkout', 'loyalty', 'discounts', 'pricing', 'inventory'],
)
def test_discounted_purchase(machine):
    with given('a loyalty card good for a $1 discount'):
        discount = 1
    with when('I buy a coffee with the discount'):
        price_paid = machine['price'] - discount
        machine['coffees'] -= 1
    with then('I pay $1'):
        assert price_paid == 1
    with then('a coffee is dispensed'):
        assert machine['coffees'] == 9


@scenario('Failure rendering (intentionally failing)')
def test_failing(machine):
    with then('the machine has 20 coffees'):
        assert machine['coffees'] == 20


@pytest.fixture
@given('a grinder connected to the machine')
def grinder():
    raise ConnectionError('the grinder does not respond')


@scenario('Error rendering (fixture setup raises)')
def test_setup_error(machine, grinder):
    with when('I grind beans for a coffee'):
        grinder['grinds'] += 1
    with then('the grinder has ground once'):
        assert grinder['grinds'] == 1


@scenario('Skipped scenario rendering')
@pytest.mark.skip(reason='demonstrates skipped status')
def test_skipped(machine):
    with then('this step never runs'):
        assert machine['coffees'] == 10


def pay_with_loyalty_card(machine, card):
    raise NotImplementedError('the machine does not read loyalty cards yet')


@scenario('Loyalty card earns a free coffee (planned feature)', tags=['loyalty'])
@pytest.mark.xfail(strict=True, reason='loyalty cards not implemented yet')
def test_loyalty_card_free_coffee(machine):
    with given('a loyalty card with nine stamps'):
        card = {'stamps': 9}
    with when('I buy a coffee with the card'):
        price_paid = pay_with_loyalty_card(machine, card)
    with then('the coffee is free'):
        assert price_paid == 0


@scenario('All cases skipped')
@pytest.mark.parametrize(
    'n',
    [
        pytest.param(1, marks=pytest.mark.skip(reason='awaiting fixture')),
        pytest.param(2, marks=pytest.mark.skip(reason='awaiting fixture')),
    ],
)
def test_parametrized_all_skipped(machine, n):
    with then('this case never runs'):
        assert machine['coffees'] == n
