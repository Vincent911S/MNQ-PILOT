"""Account-pinned candidate transport. Direct and inherited mutation paths denied."""
from .practice_policy import PracticeFault
from .practice_smoke import SmokeClient
from .projectx import ProjectX, ProjectXError


class CandidateClient(SmokeClient):
    def __init__(self, username, key, policy):
        super().__init__(username, key, policy)
        self.entry_payload = None
        self.entry_candidate_id = policy.candidate_id
        self.entry_side = -1
        self.allowed_cancel = set()
        self.close_allowed = False
        self.entry_count = 0
        self.order_key = None
        self.readback_pending = lambda: False

    def mutate(self, journal, path, payload):
        if self.readback_pending():
            raise PracticeFault('Mutation blocked while account readback is pending')
        policy = self.envelope
        if (not policy.approved or not policy.prior_review_complete
                or payload.get('accountId') != policy.account_id):
            raise ProjectXError('Reviewed, account-pinned local approval required')
        if path == 'Order/place':
            if (not self.entry_payload or payload != self.entry_payload or
                    self.entry_count >= policy.max_entries):
                raise PracticeFault('Entry outside the deterministic candidate envelope')
            expected = policy.payload(payload['limitPrice'], abs(payload['stopLossBracket']['ticks']),
                                      abs(payload['takeProfitBracket']['ticks']), payload['customTag'], payload['size'],
                                      candidate_id=self.entry_candidate_id, side=self.entry_side)
            if payload != expected:
                raise PracticeFault('Invalid candidate order')
            key = 'entry-' + payload['customTag']
        elif path == 'Order/cancel':
            if (set(payload) != {'accountId', 'orderId'} or type(payload['orderId']) is not int
                    or payload['orderId'] not in self.allowed_cancel):
                raise PracticeFault('Cancel requires a currently owned order')
            key = 'cancel-' + str(payload['orderId'])
        elif path == 'Position/closeContract':
            if (not self.close_allowed or not self.order_key or payload != {
                    'accountId': policy.account_id, 'contractId': policy.contract_id}):
                raise PracticeFault('Close requires a verified exclusively owned position')
            key = 'close-' + self.order_key
        else:
            raise ProjectXError('Mutation outside candidate scope')
        with self.lock:
            journal.intent(key, path, payload)
            if path == 'Order/place':
                self.entry_count += 1  # uncertain dispatch consumes the slot
            self._ticket = (path, dict(payload))
            self.practice_id = policy.account_id
            try:
                result = ProjectX.call(self, path, payload)
                if (not isinstance(result, dict) or result.get('success') is not True
                        or result.get('errorCode', 0) != 0):
                    raise ProjectXError('Mutation not acknowledged')
                oid = result.get('orderId')
                if path == 'Order/place' and (type(oid) is not int or oid <= 0):
                    raise ProjectXError('Order identity missing; reconcile without retry')
                journal.append('mutation_ack', key=key, order_id=oid if type(oid) is int else None)
                return result
            except ProjectXError as error:
                journal.append('mutation_failed', key=key, endpoint=path,
                    diagnostic=getattr(error, 'diagnostic', None), exception=type(error).__name__)
                raise
            finally:
                self.practice_id = self._ticket = None
