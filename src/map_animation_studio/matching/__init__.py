"""Road-to-image matching algorithms."""

from map_animation_studio.matching.edge_matcher import MatchingConfig, MatchingError
from map_animation_studio.matching.sequence import (
    SequenceMatchingConfig,
    SequenceMatchSummary,
    match_frame_sequence,
)

__all__ = [
    "MatchingConfig",
    "MatchingError",
    "SequenceMatchingConfig",
    "SequenceMatchSummary",
    "match_frame_sequence",
]
