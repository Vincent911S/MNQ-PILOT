from datetime import timedelta
import unittest

from pilot.practice_candidate_feed import CandidateFeed, market_reason
from pilot.practice_smoke_feed import FeedError
from test_practice_candidate import NOW, POLICY


class MetadataQuoteTests(unittest.TestCase):
    def setUp(self):
        self.at = NOW
        self.feed = CandidateFeed(None,POLICY.contract_id,clock=lambda:self.at)
        self.feed.acks = {'quotes','trades'}

    def quote(self, row):
        return {'type':1,'target':'GatewayQuote',
                'arguments':[POLICY.contract_id,{'symbol':'F.US.MNQ',**row}]}

    def trade(self, **changes):
        return {'type':1,'target':'GatewayTrade','arguments':[POLICY.contract_id,
            {'symbolId':'F.US.MNQ','timestamp':self.at.isoformat(),
             'price':23000.,'volume':1,'type':1,**changes}]}

    def seed(self):
        self.feed.accept(self.quote({'timestamp':self.at.isoformat(),
                                    'bestBid':23000.,'bestAsk':23000.25}))
        self.feed.accept(self.trade())
        self.feed.events.get_nowait()

    def test_observed_metadata_patch_does_not_create_market_state(self):
        self.feed.accept(self.quote({'lastUpdated':NOW.isoformat()}))
        self.assertIsNone(self.feed.bid)
        self.assertIsNone(self.feed.ask)
        self.assertIsNone(self.feed.trade)
        self.assertEqual(market_reason(self.feed,NOW),'BID_MISSING')
        self.assertTrue(self.feed.events.empty())
        self.assertEqual(self.feed.sequence,0)
        self.assertEqual(len(self.feed.diagnostics()['observations']),1)

    def test_metadata_patch_never_refreshes_old_prices_or_receipt_ages(self):
        self.seed()
        before=(self.feed.bid,self.feed.ask,self.feed.trade)
        self.at += timedelta(seconds=3)
        self.feed.accept(self.quote({'lastUpdated':self.at.isoformat()}))
        self.assertEqual((self.feed.bid,self.feed.ask,self.feed.trade),before)
        self.assertEqual(market_reason(self.feed,self.at),'BID_EVENT_STALE_OR_FUTURE')
        with self.assertRaises(FeedError):self.feed.snapshot()
        self.assertTrue(self.feed.events.empty())

    def test_subsequent_price_and_trade_updates_continue_normally(self):
        self.seed()
        self.feed.accept(self.quote({'lastUpdated':NOW.isoformat()}))
        self.at += timedelta(milliseconds=100)
        self.feed.accept(self.quote({'timestamp':self.at.isoformat(),'bestBid':23000.25}))
        self.feed.accept(self.trade(price=23000.25))
        event=self.feed.events.get_nowait()
        self.assertEqual(event.sequence,2)
        self.assertEqual(event.timestamp,self.at)
        self.assertEqual(self.feed.snapshot().trade,23000.25)
        self.assertIsNone(market_reason(self.feed,self.at))

    def test_price_patch_without_timestamp_still_rejected_even_with_last_updated(self):
        self.seed()
        before=(self.feed.bid,self.feed.ask)
        for side in ('bestBid','bestAsk'):
            with self.subTest(side=side),self.assertRaisesRegex(FeedError,'Missing event timestamp'):
                self.feed.accept(self.quote({side:23001.,'lastUpdated':NOW.isoformat()}))
            self.assertEqual((self.feed.bid,self.feed.ask),before)

    def test_unchanged_untimed_sides_are_noops_without_refreshing_stale_prices(self):
        self.seed(); before=(self.feed.bid,self.feed.ask,self.feed.trade)
        self.at += timedelta(seconds=3)
        for patch in ({'bestAsk':23000.25}, {'bestBid':23000.}, {'bestBid':23000.,'bestAsk':23000.25}):
            self.feed.accept(self.quote({**patch,'lastUpdated':self.at.isoformat()}))
            self.assertEqual((self.feed.bid,self.feed.ask,self.feed.trade),before)
            self.assertEqual(self.feed.observations[-1]['disposition'],'UNCHANGED_UNTIMED_QUOTE_IGNORED')
        self.assertEqual(market_reason(self.feed,self.at),'BID_EVENT_STALE_OR_FUTURE')
        self.assertTrue(self.feed.events.empty())
        with self.assertRaises(FeedError): self.feed.snapshot()

    def test_untimed_unknown_changed_or_invalid_sides_never_partially_update(self):
        with self.assertRaises(FeedError): self.feed.accept(self.quote({'bestAsk':23000.25}))
        self.seed(); before=(self.feed.bid,self.feed.ask)
        for row in ({'bestBid':23000.,'bestAsk':23001.}, {'bestBid':23001.,'bestAsk':23000.25},
                    {'bestBid':None}, {'bestAsk':0}, {'bestAsk':float('nan')},
                    {'bestAsk':23000.25,'timestamp':None}, {'bestAsk':23000.25,'timestamp':'bad'}):
            with self.subTest(row=row), self.assertRaises(FeedError): self.feed.accept(self.quote(row))
            self.assertEqual((self.feed.bid,self.feed.ask),before)

    def test_timestamped_prices_continue_after_unchanged_patch(self):
        self.seed()
        self.feed.accept(self.quote({'bestAsk':23000.25,'lastUpdated':NOW.isoformat()}))
        self.at += timedelta(milliseconds=100)
        self.feed.accept(self.quote({'timestamp':self.at.isoformat(),'bestAsk':23000.5}))
        self.assertEqual(self.feed.ask,(23000.5,self.at,self.at))

    def test_null_price_is_not_absent_and_remains_invalid(self):
        with self.assertRaisesRegex(FeedError,'Invalid MNQ price'):
            self.feed.accept(self.quote({'bestBid':None,'timestamp':NOW.isoformat()}))

    def test_missing_trade_timestamp_remains_invalid_without_enqueue(self):
        message=self.trade()
        del message['arguments'][1]['timestamp']
        message['arguments'][1]['lastUpdated']=NOW.isoformat()
        with self.assertRaisesRegex(FeedError,'Missing event timestamp'):
            self.feed.accept(message)
        self.assertTrue(self.feed.events.empty())
        self.assertIsNone(self.feed.trade)

    def test_non_price_quote_still_requires_matching_contract_and_symbol(self):
        message=self.quote({'lastUpdated':NOW.isoformat()})
        message['arguments'][0]='OTHER'
        with self.assertRaisesRegex(FeedError,'contract mismatch'):self.feed.accept(message)
        with self.assertRaisesRegex(FeedError,'symbol mismatch'):
            self.feed.accept(self.quote({'symbol':'OTHER'}))

    def test_last_price_only_quote_does_not_substitute_for_trade(self):
        self.feed.accept(self.quote({'lastPrice':23000.,'lastUpdated':NOW.isoformat()}))
        self.assertIsNone(self.feed.trade)
        self.assertTrue(self.feed.events.empty())


if __name__ == '__main__':unittest.main()
