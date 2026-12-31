"""Distance decay for the baseline destination choice model."""

from math import fsum

DISTANCE_DECAY_M = 500
DISTANCE_DECAY_EXPONENT = 2


def destination_weights(candidates, decay, *, exponent=DISTANCE_DECAY_EXPONENT):
    weights = [
        capacity / (1 + distance / decay) ** exponent for distance, _, capacity in candidates
    ]
    return weights, fsum(weights)
