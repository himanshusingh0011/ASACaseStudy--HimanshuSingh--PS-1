# Zamp_Solution

Zamp ASA case study, **PS-1: invoice processing, from PDF to a reasoned AP decision.**

- [Process map](docs/01_process_map.md): principles, assumptions, pipeline stages, rules catalogue, decision model, output format
- [Test data & edge-case plan](docs/02_test_data_plan.md): reference data, hand-checked scenarios, demo order
- [Tech stack](docs/03_tech_stack.md): what each tool is for and why

## Quick start

```powershell
py -3.13 -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
.venv\Scripts\python scripts\generate_test_data.py   # all reference data, invoice PDFs, expected outcomes
.venv\Scripts\python scripts\verify_test_data.py     # checks every file has the property its scenario needs
```

The single source of truth for test data is [data/scenarios.yaml](data/scenarios.yaml). Generated files are committed so the demo never depends on regeneration.
