# Hanabi

A Python implementation of the cooperative card game Hanabi.

The project keeps the rules engine separate from interfaces:

- `hanabi_engine.py` contains the pure game logic.
- `hanabi_ui.py` contains the terminal UI.
- `hanabi_web.py` serves a browser-based hot-seat web app.
- `test_hanabi.py` covers the engine with unit tests.

## Web app

Run the web app with Python 3.10+:

```bash
python3 hanabi_web.py
```

Then open http://localhost:8000.

The web app uses only the Python standard library. It keeps one in-memory game at a time, so restart the server to clear all state.

## Tests

Install pytest if needed, then run:

```bash
python3 -m pytest -q
```
