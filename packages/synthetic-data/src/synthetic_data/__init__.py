"""Configurable synthetic supply-chain data generator with ground truth (ADR-019).

Output is always ``SYNTHETIC``: it validates pipelines, calculations and injected-defect
detection; it does not establish real-world predictive accuracy (AGENTS.md §4).
"""

import os

# openpyxl switches to lxml for XML output whenever lxml is importable (python-docx brings it,
# CA-061), which changes XLSX bytes. Pin the standard-library writer so generated workbooks stay
# byte-identical across environments. Must run before openpyxl is first imported.
os.environ.setdefault("OPENPYXL_LXML", "False")

__version__ = "0.2.0"
GENERATOR_NAME = "msa-synthetic-data"
