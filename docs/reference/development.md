# Development

```bash
git clone https://github.com/jwklijnsma/voice && cd voice
python3 -m venv .venv && . .venv/bin/activate
pip install -e ".[dev,whisper]"     # or [dev,mlx] on Apple Silicon
pytest -q && ruff check .
voice serve --open
```

The tests use a fake Whisper and a fake Ollama, so they need neither.

## Layout

| Path | |
|---|---|
| `src/voice/audio.py` | sentence detection (energy VAD) |
| `src/voice/stt.py` | Whisper backends and hallucination filter |
| `src/voice/translate.py` | Ollama client, prompts (both directions), failover |
| `src/voice/tls.py` | local certificate authority for `--https` |
| `src/voice/session.py` | the per-connection pipeline |
| `src/voice/server.py` | FastAPI app |
| `src/voice/static/` | the web and phone UI, manifest, service worker, icons (no build step) |
| `scripts/install-macos.sh` | macOS installer and app launcher |
| `docs/` | this site ([Zensical](https://zensical.org)) |

## Docs

```bash
pip install -r requirements-docs.txt
zensical serve
```

## CI

| Workflow | |
|---|---|
| `lint.yml` | ruff, pytest, shellcheck, Docker build - every push and PR |
| `docs.yml` | builds this site (strict) and publishes it to GitHub Pages from `main` |
| `reviewdog.yml` | actionlint, shellcheck, ruff and yamllint findings as PR comments |
| `release.yml` / `auto-release.yml` | tag and GitHub release after merged PRs |
| `renovate.yml` / `automerge.yml` | dependency updates, merged when green (patch/minor) |

Jobs run on `ubuntu-latest`. To use a self-hosted runner, set the repository
variable `RUNS_ON` to its labels as JSON, e.g. `["self-hosted","projects"]`.
