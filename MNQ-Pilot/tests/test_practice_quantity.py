"""Multi-contract risk, fill and protection checks with no broker access."""
from copy import deepcopy
from dataclasses import replace
from datetime import timedelta
import unittest
from unittest.mock import patch

import test_practice_candidate as fixtures
from pilot.practice_policy import entry_plan, reconcile_round_trip
from pilot.practice_smoke_readback import normalize_rows
from pilot.practice_readback import read_candidate_snapshot

POLICY, NOW = fixtures.POLICY, fixtures.NOW


def plan(distance=4., **limits):
    signal = replace(fixtures.signal(), stop=23000.+distance, target=23000.-distance*2.5)
    return entry_plan(POLICY, signal, fixtures.prices(), {**fixtures.path(), **limits}, NOW)


def split_fills():
    s = fixtures.snapshot(True)
    # Ten contracts: three at 23000, seven at 23000.25.
    s['orders'][0]['filledPrice'] = 23000.175
    first = s['trades'][0]
    first.update(size=3, fees=1.08)
    second = {**first, 'id': 12, 'size': 7, 'price': 23000.25, 'fees': 2.52}
    exit_fill = s['trades'][1]
    exit_fill.update(profitAndLoss=203.5, creationTimestamp=(NOW+timedelta(seconds=1)).isoformat())
    s['trades'] = [first, second, exit_fill]
    s['account']['balance'] = 150191.30
    return s


class QuantityRiskTests(unittest.TestCase):
    def test_ten_point_geometry_sizes_ten_with_costs_and_near_500_target(self):
        p = plan(10)
        self.assertEqual((p['quantity'], p['risk'], p['planned_net_target']), (10, 237.2, 487.8))
        self.assertEqual((p['stop'], p['target']), (23010., 22975.))

    def test_twenty_point_geometry_sizes_five_without_changing_signal(self):
        p = plan(20)
        self.assertEqual((p['quantity'], p['risk'], p['planned_net_target']), (5, 218.6, 493.9))
        self.assertEqual((p['stop'], p['target']), (23020., 22950.))

    def test_small_atr_does_not_force_larger_stop_or_500_profit(self):
        p = plan(4)
        self.assertEqual((p['quantity'], p['risk'], p['planned_net_target']), (10, 117.2, 187.8))

    def test_minimum_five_blocks_wide_stop(self):
        with self.assertRaisesRegex(ValueError, 'Five contracts'):
            plan(25)

    def test_risk_contracts_shrink_for_daily_loss_and_overall_reserve(self):
        for limits in ({'day_net': -850.}, {'net': -1650.}):
            p = plan(10, **limits)
            self.assertEqual((p['quantity'], p['risk']), (6, 142.32))
        for limits in ({'day_net': -900.}, {'net': -1700.}):
            with self.assertRaises(ValueError):
                plan(10, **limits)

    def test_daily_profit_headroom_sizes_down_or_skips(self):
        self.assertEqual(plan(10, day_net=1200.)['quantity'], 6)
        with self.assertRaises(ValueError):
            plan(10, day_net=1300.)

    def test_payload_rejects_out_of_range_or_risk_excess_before_transport(self):
        for qty, stop in ((4, 40), (11, 40), (True, 40), (10., 40), (10, 80)):
            with self.subTest(qty=qty, stop=stop), self.assertRaises(ValueError):
                POLICY.payload(23000., stop, int(stop*2.5), 'pilot-candidate-test', qty)
        with self.assertRaises(ValueError):
            replace(POLICY, trade_risk=251.)
        with self.assertRaises(ValueError):
            replace(POLICY, min_contracts=1)


class QuantityReadbackTests(unittest.TestCase):
    def test_fractional_average_requires_explicit_opt_in(self):
        row = split_fills()['orders'][0]
        with self.assertRaises(ValueError):
            normalize_rows([row], 'orders', 123, POLICY.contract_id)
        rows = normalize_rows([row], 'orders', 123, POLICY.contract_id, allow_average_prices=True)
        self.assertEqual(rows[0]['filledPrice'], 23000.175)

    def test_position_average_opt_in_does_not_allow_invalid_tick_totals(self):
        row = {'id': 5, 'accountId': 123, 'contractId': POLICY.contract_id,
               'creationTimestamp': NOW.isoformat(), 'type': 2, 'size': 10, 'averagePrice': 23000.175}
        self.assertEqual(normalize_rows([row], 'positions', 123, POLICY.contract_id,
                                       allow_average_prices=True)[0]['averagePrice'], 23000.175)
        row['averagePrice'] = 23000.173
        with self.assertRaises(ValueError):
            normalize_rows([row], 'positions', 123, POLICY.contract_id, allow_average_prices=True)

    def test_limit_stop_and_actual_trade_prices_stay_tick_aligned(self):
        for field in ('limitPrice', 'stopPrice'):
            row = fixtures.snapshot()['orders'][0]
            row[field] = 23000.175
            with self.assertRaises(ValueError):
                normalize_rows([row], 'orders', 123, POLICY.contract_id, allow_average_prices=True)
        row = fixtures.snapshot()['trades'][0]
        row['price'] = 23000.175
        with self.assertRaises(ValueError):
            normalize_rows([row], 'trades', 123, POLICY.contract_id, allow_average_prices=True)

    def test_candidate_reader_explicitly_enables_averages(self):
        with patch('pilot.practice_readback.read_snapshot', return_value={}) as reader:
            read_candidate_snapshot(None, POLICY, NOW, lambda: NOW)
        self.assertTrue(reader.call_args.kwargs['allow_average_prices'])

    def test_split_fill_weighted_average_fees_and_balance(self):
        s = split_fills()
        r = reconcile_round_trip(s['orders'], s['trades'], 1, plan(), 150000., s['account']['balance'])
        self.assertAlmostEqual(r['entry'], 23000.175)
        self.assertEqual((r['quantity'], r['gross'], r['fees'], r['net']), (10, 203.5, 12.2, 191.3))

    def test_multiple_fully_filled_exit_orders_account_for_exact_quantity(self):
        s = split_fills()
        s['orders'][2].update(size=4, fillVolume=4)
        s['orders'].append({**s['orders'][2], 'id': 4, 'size': 6, 'fillVolume': 6})
        s['trades'][2].update(size=4, fees=1.44, profitAndLoss=81.4)
        s['trades'].append({**s['trades'][2], 'id': 14, 'orderId': 4, 'size': 6,
                            'fees': 2.16, 'profitAndLoss': 122.1})
        self.assertEqual(reconcile_round_trip(s['orders'], s['trades'], 1, plan(),
                                             150000., s['account']['balance'])['net'], 191.3)

    def test_missing_duplicate_excess_wrong_average_and_partial_terminal_fail(self):
        for fault in ('missing', 'duplicate', 'excess', 'average', 'partial', 'fee', 'early_exit'):
            s = split_fills()
            if fault == 'missing': s['trades'].pop(1)
            if fault == 'duplicate': s['trades'].append(deepcopy(s['trades'][1]))
            if fault == 'excess': s['trades'][1]['size'] = 8
            if fault == 'average': s['orders'][0]['filledPrice'] = 23000.25
            if fault == 'partial': s['orders'][0].update(status=3, fillVolume=7)
            if fault == 'fee': s['trades'][1]['fees'] = .36
            if fault == 'early_exit': s['trades'][2]['creationTimestamp'] = (NOW-timedelta(seconds=1)).isoformat()
            with self.subTest(fault=fault), self.assertRaises(ValueError):
                reconcile_round_trip(s['orders'], s['trades'], 1, plan(), 150000., s['account']['balance'])


class QuantityProtectionTests(unittest.TestCase):
    def setUp(self):
        # Reuse setup only; do not inherit and rerun the unrelated suite.
        fixtures.RunTests.setUp(self)

    def test_open_pnl_and_full_brackets_scale_to_ten(self):
        self.run.observe(fixtures.snapshot())
        self.assertEqual(self.run.position['quantity'], 10)
        self.assertEqual(self.run.position['unrealized'], -11.1)
        self.assertTrue(self.run.active['protection_seen'])

    def test_fractional_average_requires_outward_tick_rounded_full_protection(self):
        s = fixtures.snapshot()
        s['orders'][0]['filledPrice'] = s['positions'][0]['averagePrice'] = 23000.175
        s['trades'] = split_fills()['trades'][:2]
        s['orders'][1]['stopPrice'] = 23004.25
        self.run.observe(s)
        self.assertTrue(self.run.active['protection_seen'])
        self.assertEqual((self.run.position['stop'], self.run.position['target']), (23004.25, 22990.))

    def test_each_bracket_side_must_cover_full_quantity(self):
        for index in (1, 2):
            s = fixtures.snapshot()
            s['orders'][index]['size'] = 5
            with self.subTest(index=index), patch.object(self.run, 'mutate') as mutation:
                self.run.observe(s)
                mutation.assert_called_once_with('Position/closeContract', contractId=POLICY.contract_id)
            self.assertEqual(self.run.reason, 'NATIVE_PROTECTION_NOT_VERIFIED')

    def test_observed_partial_entry_exit_or_conflicting_readback_never_mutates(self):
        for fault in ('entry', 'exit', 'remaining', 'conflicting'):
            s = fixtures.snapshot()
            if fault == 'entry': s['orders'][0].update(fillVolume=5, status=1)
            if fault == 'exit': s['orders'][2].update(fillVolume=5, filledPrice=22990.)
            if fault == 'remaining': s['positions'][0]['size'] = 5
            if fault == 'conflicting': s['orders'][2].update(fillVolume=10, status=2, filledPrice=22990.)
            with self.subTest(fault=fault), patch.object(self.run, 'mutate') as mutation:
                with self.assertRaises(ValueError): self.run.observe(s)
                mutation.assert_not_called()
                self.assertFalse(self.api.close_allowed)
                self.assertFalse(self.api.allowed_cancel)
                self.assertIsNotNone(self.run.active)
                self.assertFalse(self.run.trades)

    def test_later_open_order_partial_parent_blocks_expiry_cancel(self):
        s = fixtures.snapshot()
        parent = s['orders'][0]
        parent.update(status=1, fillVolume=0, filledPrice=None)
        s.update(orders=[parent], trades=[], positions=[], open=[deepcopy(parent)])
        s['open'][0].update(fillVolume=5, filledPrice=23000.)
        self.run.monotonic = lambda: 16
        with patch.object(self.run, 'mutate') as mutation:
            with self.assertRaisesRegex(ValueError, 'Open order conflicts'):
                self.run.observe(s)
        mutation.assert_not_called()
        self.assertFalse(self.api.allowed_cancel)

    def test_later_open_exit_fill_blocks_close_of_older_full_position(self):
        s = fixtures.snapshot()
        s['open'] = deepcopy(s['open'])
        s['open'][1].update(status=2, fillVolume=10, filledPrice=22990.)
        with patch.object(self.run, 'mutate') as mutation:
            with self.assertRaisesRegex(ValueError, 'Open order conflicts'):
                self.run.observe(s)
        mutation.assert_not_called()
        self.assertFalse(self.api.close_allowed)

    def test_trade_fill_conflicting_with_history_blocks_cancel_or_close(self):
        for fault in ('pending_entry', 'exit', 'missing_entry'):
            s = fixtures.snapshot()
            if fault == 'pending_entry':
                parent = s['orders'][0]
                parent.update(status=1, fillVolume=0, filledPrice=None)
                s.update(orders=[parent], positions=[], open=[deepcopy(parent)])
                self.run.monotonic = lambda: 16
            if fault == 'exit':
                s['trades'] = fixtures.snapshot(True)['trades']
            if fault == 'missing_entry':
                s['trades'] = []
            with self.subTest(fault=fault), patch.object(self.run, 'mutate') as mutation:
                with self.assertRaisesRegex(ValueError, 'matching trade evidence'):
                    self.run.observe(s)
                mutation.assert_not_called()
                self.assertFalse(self.api.allowed_cancel)
                self.assertFalse(self.api.close_allowed)


if __name__ == '__main__':
    unittest.main()
