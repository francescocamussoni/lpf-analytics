"""Base analyzer ABC."""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any

AnalysisResult = tuple[Any, Any]


class BaseAnalyzer(ABC):
    """Abstract base class for all analysis modules."""

    @abstractmethod
    def run(self, *args: Any, **kwargs: Any) -> AnalysisResult:
        """Execute the analysis and return ``(Figure, stats_dict)``."""
