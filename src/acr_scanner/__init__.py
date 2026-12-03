"""acr-scanner: how ready is an online store for AI shopping agents?

    >>> from acr_scanner import scan, score
    >>> evidence = scan("example.com")
    >>> result = score(evidence)
    >>> result.total, result.grade

The evidence is collected once; the score is a pure function of it and of the versioned grid
(``acr_scanner.methodology``), so evidence can be rescored when the grid changes without a new request.
"""
from .collect import looks_like_store, scan
from .methodology import load as methodology
from .score import Score, grade, score, score_tuple
from .version import __version__

__all__ = ["scan", "score", "score_tuple", "grade", "Score", "methodology", "looks_like_store", "__version__"]
