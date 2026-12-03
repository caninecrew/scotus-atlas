# SCOTUS Atlas

SCOTUS Atlas is a static U.S. Supreme Court case library published from `docs/` on GitHub Pages.

- `docs/index.html` contains the case cards. Its search and term filter use `docs/assets/library.js`.
- `docs/cases/` contains the starter case pages. Each links to the published U.S. Reports opinion.
- `docs/assets/atlas.css` styles the catalogue and case reader. Keep `docs/CNAME` and `docs/.nojekyll` when publishing.

To preview locally, run `python3 -m http.server 8000 --directory docs` from the repository root and open `http://localhost:8000/` on the same machine.

## Sources and attribution

The layout adapts Tabler’s [Search Results](https://preview.tabler.io/search-results.html) and [Prose](https://preview.tabler.io/prose.html) examples. The compiled stylesheet is from [Tabler 1.8.0](https://www.npmjs.com/package/@tabler/core/v/1.8.0) ([MIT license](docs/assets/tabler/LICENSE)). The Spectral typeface is distributed under the [SIL Open Font License](docs/assets/spectral/LICENSE).

Document previews are derived from the first pages of the official U.S. Reports editions of [Carpenter v. United States](https://www.govinfo.gov/app/details/USREPORTS-585/USREPORTS-585-296) and [Riley v. California](https://www.govinfo.gov/app/details/USREPORTS-573/USREPORTS-573-373).
