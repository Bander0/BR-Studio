# BR Studio — Game Localization

**Version 1.32 · Experimental development preview**

BR Studio is a Windows-first Python desktop application for game localization, with a particular focus on English-to-Arabic translation. It aims to make game text easier to extract, translate, review and export while protecting original files. It is not a universal game translator and is not yet production-ready.

## Implemented components

- Bilingual Arabic/English Tkinter interface, game scanning, project saving and translation review.
- Text adapters for structured JSON, CSV/TSV, PO, Ren’Py translation scripts and subtitle formats; experimental engine-specific adapters for selected Unity, Unreal, Katana and HITMAN assets.
- Local MADLAD and OPUS translation backends, plus optional OpenAI-compatible cloud or local-server endpoints.
- Translation memory, glossary, batching, placeholder checks, progress and cancellation.
- Patch export, source verification, backups and restoration workflows.
- Experimental Windows OCR and screen translation, Arabic text and font compatibility tools.

## Development setup

Python 3.10+ with Tkinter is the original launcher requirement. The source includes Windows scripts (`START.bat`, `BUILD-EXE.bat`) that install dependencies. Review scripts before running. They currently contain different UnityPy pins (1.24.0 and 1.29.0); installation and native Windows builds have not been verified for this snapshot. Prefer an isolated Python environment. Model weights are not included; they are downloaded separately or supplied locally. Do not commit API credentials or game assets.

The source distribution intentionally excludes third-party Windows executables, DLLs and the RPKG hash list. For relevant adapters, obtain compatible tools from their upstream releases, and place the required files in the corresponding `vendor` directories or use the supported PATH lookup:

- repak: https://github.com/trumank/repak/tree/v0.2.3 (Windows: `vendor/repak/repak.exe`).
- RPKG Tool: https://github.com/glacier-modding/RPKG-Tool/releases/tag/v2.35.0 (Windows: `vendor/rpkg/rpkg-cli.exe` and its required supporting files).

The existing PyInstaller spec expects bundled tools, so restore those dependencies before attempting a full executable build. These instructions are not a verified Windows installation procedure.

## Tests

```sh
python -m unittest discover -s tests -v
# On Linux with a virtual display:
xvfb-run -a python -m unittest discover -s tests -v
```

This source snapshot was tested in Linux with Python 3.13.5 and Xvfb: **160 discovered, 153 passed, 7 skipped, 0 failures**. Skips concern Windows ICU/system fonts and repak integration. Some tests use synthetic fixtures and mocked inference; this is not evidence of compatibility with commercial games, live model accuracy, GPU performance or a successful native Windows build.

## Roadmap and limitations

- Validate extraction, repacking and actual Arabic rendering on supported game versions.
- Improve format detection, error messages, translation accuracy and UI usability.
- Reconcile dependency pins and verify reproducible Windows builds.
- Expand real integration tests and document engine-specific limitations.

Use only with game files you are authorized to modify. Keep backups and avoid modifying protected online or anti-cheat-enabled games. This repository does not distribute commercial games or model weights.

## Contributing and licensing

Reproducible bug reports and small synthetic test fixtures are welcome. Do not upload proprietary game content, secrets or personal data. Third-party notices and existing licenses are preserved. The project-wide license must be selected by the rights holder before public open-source release.

See `THIRD-PARTY-NOTICES.txt`, the licenses in `vendor`, `ue_dds` and `branding/fonts`, and historical notes in `README-legacy-ar.md` and `RELEASE-*.md`.
