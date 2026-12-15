"""Action Recommendation module (PROJECT_SCOPE.md §9): deterministic, advisory, rule-based.

Inputs are the shared contracts only: observed domain records, ``ShortageForecast`` and
``EtaPrediction`` records. Outputs are ``ActionRecommendation`` records. Nothing is executed:
commercial actions are always gated by human approval.
"""

__version__ = "0.1.0"
MODULE_NAME = "msa-action-recommendation"
