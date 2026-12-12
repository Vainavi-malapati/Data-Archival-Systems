"""ArchivalIQ shared decision core (ADR-002).

Pure domain logic shared by the live application and the research simulator:
pricing, cost, policy, features, forecasting, decisions, synthetic workloads and replay.
No FastAPI, SQLAlchemy or Boto3 imports are allowed in this package.
"""

STORAGE_CLASSES = ("STANDARD", "STANDARD_IA", "GLACIER")
COLDNESS = {"STANDARD": 0, "STANDARD_IA": 1, "GLACIER": 2}
