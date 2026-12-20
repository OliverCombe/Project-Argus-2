# Project-Argus
Teutonnia

Backend manual run:
python -m uvicorn api:app --reload

Bot manual run:
python bot.py

I use Ruff for static analysis. Bash code test:
python -m ruff check . --select F821

Regression suite:
python -m pytest --tb=short

My bash copy-pastes^
