"""PFZ engine placeholder: intentionally no scoring engine (Gate E Option A).

Gate E was decided by the user on 28 Dec 2026 as Option A: do not invent an
INCOIS suitability index. Official INCOIS research (docs/agent_reports/W3.md)
found no official 0..1 cell-level method for ORCA's coarse model SST and
chlorophyll inputs. The public compute_pfz tool therefore returns an honest
insufficient_data envelope in backend/app/tools/pfz.py.
"""
