"""Logistics data collector service (``services/logistics-collector``).

Only the MPB dataset 99641 reader and profiler exist (P5-WP2). There is no scheduling,
no continuous collection, no storage and no shared logistics contract here: the records
produced are an internal raw model, not ``packages/logistics-contracts`` events.
"""

__version__ = "0.1.0"
