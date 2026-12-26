# Working on this repo

- **Never move a real vacuum without asking the owner first.** Status and saved
  map requests are safe. Everything else in `commands.py` is not.
- **Never commit captured maps or messages.** They show the layout of someone's
  home. Tests use the pretend vacuum in `tests/fake_vacuum.py`.
- `protocol/` must not import Home Assistant.
- When something is confirmed on a real vacuum, update the tables in
  `docs/PROTOCOL.md` and `README.md`.
- Before finishing, run `uv run pytest`, `uv run ruff check` and
  `uv run ruff format`.
