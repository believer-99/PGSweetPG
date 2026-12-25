# Development workflow

- Make small, meaningful commits as development progresses. Use descriptive Conventional Commit-style messages (`feat:`, `fix:`, `docs:`, `test:`, `chore:`).
- Update `docs/ROADMAP.md` and `CHANGELOG.md` as features are implemented; record material tradeoffs in `docs/ARCHITECTURE.md`. Document experiments, methods and results before claiming improvements.
- Run `python -m unittest discover -s tests -v` and `node --check static/app.js` before merging changes. Test the map/interface in a real browser when available.
- Never commit credentials, `.env`, personal contact data, private datasets, or unlicensed source material. Keep provider keys server-side. Preserve third-party licenses and OSM attribution.
- Keep synthetic data and real prospects separate. Unknown information must not become a fabricated value or confirmation.
- Use feature branches for larger or risky changes; do not rewrite published history without explicit approval.
