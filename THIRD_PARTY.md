# Third-party code in this repository

| Folder | Project | Source | Version | Licence |
| --- | --- | --- | --- | --- |
| `addons/muk_web_theme`, `muk_web_appsbar`, `muk_web_chatter`, `muk_web_colors`, `muk_web_dialog` | MuK Backend Theme | https://github.com/muk-it/odoo-modules, branch 18.0, commit 591f8ce | 18.0.1.x | LGPL-3 |
| `addons/queue_job` | OCA Job Queue | https://github.com/OCA/queue, branch 18.0, commit 45bc009 | 18.0.4.2.1 | LGPL-3 |
| `addons/ittify_kol/static/fonts/bricolage-grotesque-*.woff2` (the two `-700` files are smaller cuts, made by `design/fonts.py`) | Bricolage Grotesque | via @fontsource-variable/bricolage-grotesque 5.3.2 | | SIL OFL 1.1 |
| `addons/ittify_kol/static/fonts/instrument-sans-*.woff2` | Instrument Sans | via @fontsource-variable/instrument-sans 5.3.1 | | SIL OFL 1.1 |
| `addons/ittify_kol/static/lib/vision` | MediaPipe Tasks for the web, and its face model | npm @mediapipe/tasks-vision | 0.10.21 (newer ones report home) | Apache-2.0 |
| `addons/ittify_kol/identity/models` | Seven small models that find, compare and test faces and read cards | [the list](addons/ittify_kol/identity/models/README.md) | | MIT, Apache-2.0 |

Copied unchanged, apart from removing tests and store screenshots. To update one, copy the new folder over the old.
At run time the container also uses Odoo Community 18 (LGPL-3) and Caddy 2 (Apache-2.0), pulled as official images. The identity check has packages of its own in
`/opt/identity`, pinned by checksum in `odoo/identity-requirements.txt`: numpy (BSD-3), ONNX Runtime (MIT), OpenCV (Apache-2.0, with FFmpeg under the LGPL-2.1), MediaPipe 0.10.32,
Abseil and FlatBuffers (Apache-2.0).

Looked at and left out, because their licence doesn't let a company use them: InsightFace's models (ArcFace, buffalo), and data sets marked non-commercial. Two sets of public
photos were used to measure how good the matching is (`design/identity/measure.py`). They aren't in here, and nothing was trained on them.
