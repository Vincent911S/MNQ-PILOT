"""Separate unarmed learned-strategy envelope; reuse the existing account risk math."""
from dataclasses import dataclass, asdict
from .practice_policy import PracticePolicy, PracticeFault, CANDIDATE, entry_plan
from .combined_policy import METHOD

CANDIDATE_ID = METHOD+'-composite'


@dataclass(frozen=True)
class CombinedSpec:
    identity: str = CANDIDATE_ID
    reward_risk: float = 2.5
    direction: str = 'both'


@dataclass(frozen=True)
class CombinedPracticePolicy(PracticePolicy):
    candidate_id: str = CANDIDATE_ID
    experiment: str = 'combined-learned-v1'

    @property
    def specs(self):
        return (CombinedSpec(),)

    def candidate(self, candidate_id, side):
        if candidate_id != CANDIDATE_ID or type(side) is not int or side not in (-1, 1):
            raise PracticeFault('Signal outside frozen learned composite')
        return self.specs[0]

    def __post_init__(self):
        if self.experiment != 'combined-learned-v1' or self.candidate_id != CANDIDATE_ID or self.test_profile != 'standard':
            raise PracticeFault('Separate standard learned Practice envelope required')
        # Delegate every account, contract and numerical limit validation to the
        # unchanged standard envelope. No inherited approval authorizes this one.
        baseline = {**asdict(self), 'candidate_id': CANDIDATE, 'experiment':'single-band'}
        PracticePolicy(**baseline)
