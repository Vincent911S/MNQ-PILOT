from copy import deepcopy
import unittest

from pilot.practice_smoke_readback import normalize_rows, summarize_closed


ACCOUNT = 123
CONTRACT = 'CON.F.US.MNQ.Z26'
STAMP = '2026-10-01T01:00:00+00:00'


def order(identity, side, price, *, status=2, fill=1, size=1, **extra):
    row = {'id': identity, 'accountId': ACCOUNT, 'contractId': CONTRACT,
           'symbolId': 'F.US.MNQ', 'creationTimestamp': STAMP,
           'updateTimestamp': STAMP, 'status': status, 'type': 1, 'side': side,
           'size': size, 'limitPrice': price if side == 0 else None,
           'stopPrice': None, 'fillVolume': fill,
           'filledPrice': price if fill else None, 'customTag': None}
    row.update(extra)
    return row


def trade(identity, order_id, side, price, pnl, fees=1.4, **extra):
    row = {'id': identity, 'accountId': ACCOUNT, 'contractId': CONTRACT,
           'creationTimestamp': STAMP, 'price': price, 'profitAndLoss': pnl,
           'fees': fees, 'side': side, 'size': 1, 'voided': False,
           'orderId': order_id}
    row.update(extra)
    return row


def evidence(exit_price=23001.0):
    orders = normalize_rows([order(10, 0, 23000.0), order(11, 1, exit_price)],
                            'orders', ACCOUNT, CONTRACT)
    gross = (exit_price - 23000.0) * 2
    trades = normalize_rows([trade(20, 10, 0, 23000.0, None),
                             trade(21, 11, 1, exit_price, gross)],
                            'trades', ACCOUNT, CONTRACT)
    return orders, trades, gross


class NormalizeRowsTests(unittest.TestCase):
    def test_sanitizes_all_supported_shapes_and_discards_unknown_fields(self):
        orders = normalize_rows([{**order(1, 0, 23000), 'secret': 'drop'}],
                                'orders', ACCOUNT, CONTRACT)
        self.assertNotIn('secret', orders[0])
        self.assertEqual(orders[0]['creationTimestamp'], STAMP)
        positions = normalize_rows([{'id': 2, 'accountId': ACCOUNT, 'contractId': CONTRACT,
                                     'creationTimestamp': STAMP, 'type': 1, 'size': 1,
                                     'averagePrice': 23000, 'ignored': 1}],
                                   'positions', ACCOUNT, CONTRACT)
        self.assertEqual(positions[0]['averagePrice'], 23000.0)
        self.assertNotIn('ignored', positions[0])

    def test_rejects_malformed_scope_duplicates_and_oversize(self):
        valid = order(1, 0, 23000)
        cases = [None, [None], [{**valid, 'accountId': 999}],
                 [{**valid, 'contractId': 'wrong'}], [valid, deepcopy(valid)],
                 [valid] * 2001]
        for rows in cases:
            with self.subTest(case=type(rows)), self.assertRaises(ValueError):
                normalize_rows(rows, 'orders', ACCOUNT, CONTRACT)

    def test_rejects_missing_values_bool_numbers_naive_time_and_inconsistent_fill(self):
        mutations = [
            lambda row: row.pop('status'),
            lambda row: row.update(id=True),
            lambda row: row.update(creationTimestamp='2026-10-01T01:00:00'),
            lambda row: row.update(size=0),
            lambda row: row.update(filledPrice=None),
            lambda row: row.update(fillVolume=0),
            lambda row: row.update(status=7),
            lambda row: row.update(updateTimestamp='2026-09-30T23:59:59+00:00'),
            lambda row: row.update(symbolId='F.US.ES'),
            lambda row: row.update(limitPrice=23000.1, filledPrice=23000.1),
            lambda row: row.update(creationTimestamp='2' * 65),
        ]
        for mutate in mutations:
            row = order(1, 0, 23000)
            mutate(row)
            with self.subTest(row=row), self.assertRaises(ValueError):
                normalize_rows([row], 'orders', ACCOUNT, CONTRACT)

    def test_all_provider_prices_require_mnq_tick_alignment(self):
        with self.assertRaises(ValueError):
            normalize_rows([{'id': 2, 'accountId': ACCOUNT, 'contractId': CONTRACT,
                             'creationTimestamp': STAMP, 'type': 1, 'size': 1,
                             'averagePrice': 23000.1}], 'positions', ACCOUNT, CONTRACT)
        with self.assertRaises(ValueError):
            normalize_rows([trade(3, 10, 0, 23000.1, None)],
                           'trades', ACCOUNT, CONTRACT)
        with self.assertRaises(ValueError):
            normalize_rows([order(4, 1, 23000, stopPrice=22990.1)],
                           'orders', ACCOUNT, CONTRACT)

    def test_does_not_replace_nullable_financial_values_with_zero(self):
        rows = normalize_rows([trade(1, 10, 0, 23000, None, fees=None)],
                              'trades', ACCOUNT, CONTRACT)
        self.assertIsNone(rows[0]['profitAndLoss'])
        self.assertIsNone(rows[0]['fees'])
        with self.assertRaises(ValueError):
            normalize_rows([trade(2, 10, 0, 23000, None, fees=-1)],
                           'trades', ACCOUNT, CONTRACT)


class SummarizeClosedTests(unittest.TestCase):
    def test_pass_requires_matched_round_trip_protection_and_reconciliation(self):
        orders, trades, gross = evidence()
        result = summarize_closed(orders, trades, 10, 23000, 50000, 50000 + gross - 2.8, True)
        self.assertEqual(result, {'status': 'PASS', 'reasons': [], 'gross': 2.0,
                                  'fees': 2.8, 'net': -.8, 'balance_change': -.8})

    def test_clean_canceled_or_expired_parent_is_inconclusive(self):
        for status in (3, 4):
            orders = normalize_rows([order(10, 0, 23000, status=status, fill=0)],
                                    'orders', ACCOUNT, CONTRACT)
            result = summarize_closed(orders, [], 10, 23000, 50000, 50000, False)
            self.assertEqual(result['status'], 'INCONCLUSIVE')

    def test_unfilled_requires_correct_parent_and_no_working_sibling(self):
        parent = normalize_rows([order(10, 0, 23000, status=3, fill=0)],
                                'orders', ACCOUNT, CONTRACT)[0]
        changed = deepcopy(parent); changed['size'] = 2
        self.assertEqual(summarize_closed([changed], [], 10, 23000, 50000, 50000, False)['status'],
                         'REVIEW_REQUIRED')
        sibling = normalize_rows([order(11, 1, None, status=1, fill=0,
                                        limitPrice=None, stopPrice=22990)],
                                 'orders', ACCOUNT, CONTRACT)[0]
        result = summarize_closed([parent, sibling], [], 10, 23000, 50000, 50000, False)
        self.assertEqual(result['status'], 'REVIEW_REQUIRED')
        self.assertIn('NONTERMINAL_ORDER', result['reasons'])

    def test_rejected_with_id_is_not_treated_as_clean_unfilled(self):
        orders = normalize_rows([order(10, 0, 23000, status=5, fill=0)],
                                'orders', ACCOUNT, CONTRACT)
        self.assertEqual(summarize_closed(orders, [], 10, 23000, 50000, 50000, True)['status'],
                         'REVIEW_REQUIRED')

    def test_missing_protection_including_immediate_exit_requires_review(self):
        orders, trades, gross = evidence()
        result = summarize_closed(orders, trades, 10, 23000, 50000, 50000 + gross - 2.8, False)
        self.assertIn('NATIVE_PROTECTION_NOT_PROVEN', result['reasons'])
        self.assertEqual(result['status'], 'REVIEW_REQUIRED')

    def test_unknown_or_mismatched_fills_require_review(self):
        orders, trades, gross = evidence()
        orders.append(normalize_rows([order(12, 1, 23002)], 'orders', ACCOUNT, CONTRACT)[0])
        result = summarize_closed(orders, trades, 10, 23000, 50000, 50000 + gross - 2.8, True)
        self.assertIn('UNKNOWN_FILLED_ORDER', result['reasons'])
        changed = deepcopy(trades)
        changed[1]['price'] = 23001.25
        result = summarize_closed(orders[:2], changed, 10, 23000, 50000, 49999.2, True)
        self.assertIn('ORDER_TRADE_MISMATCH', result['reasons'])

    def test_parent_payload_and_fill_chronology_must_match(self):
        orders, trades, _ = evidence()
        changed = deepcopy(orders); changed[0]['limitPrice'] = 23000.25
        result = summarize_closed(changed, trades, 10, 23000, 50000, 49999.2, True)
        self.assertIn('PARENT_LIMIT_ORDER_MISMATCH', result['reasons'])
        changed = deepcopy(trades)
        changed[0]['creationTimestamp'] = '2026-10-01T01:00:01+00:00'
        result = summarize_closed(orders, changed, 10, 23000, 50000, 49999.2, True)
        self.assertIn('EXIT_PRECEDES_ENTRY', result['reasons'])

    def test_voided_quantity_limit_tick_fees_pnl_and_balance_fail_closed(self):
        cases = []
        orders, trades, _ = evidence()
        altered = deepcopy(trades); altered[1]['voided'] = True
        cases.append((orders, altered, 23000, 49999.2, 'VOIDED_TRADE'))
        altered = deepcopy(trades); altered[1]['size'] = 2
        cases.append((orders, altered, 23000, 49999.2, 'FILL_QUANTITY_MISMATCH'))
        cases.append((orders, trades, 22999.75, 49999.2, 'ENTRY_ABOVE_LIMIT'))
        altered = deepcopy(trades); altered[1]['fees'] = None
        cases.append((orders, altered, 23000, 49999.2, 'FEES_MISSING'))
        altered = deepcopy(trades); altered[0]['profitAndLoss'] = 0.0
        cases.append((orders, altered, 23000, 49999.2, 'PROVIDER_PNL_SCOPE_AMBIGUOUS'))
        cases.append((orders, trades, 23000, 50000, 'BALANCE_RECONCILIATION_MISMATCH'))
        for order_rows, trade_rows, limit, end, reason in cases:
            with self.subTest(reason=reason):
                result = summarize_closed(order_rows, trade_rows, 10, limit, 50000, end, True)
                self.assertEqual(result['status'], 'REVIEW_REQUIRED')
                self.assertIn(reason, result['reasons'])


if __name__ == '__main__':
    unittest.main()
