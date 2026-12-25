# Third-party components

OpenPointStitcher itself is licensed under the GNU Affero General Public License, version 3 (`LICENSE`). It is built
on the open-source components and fonts below. Versions are the ones pinned in `requirements-lock.txt` and
`ui-src/package-lock.json`. None of them is GPL-2.0-only or otherwise known to be incompatible with AGPL v3. This list
is a guide, not legal advice; each component's own license text, shipped with the component, is what applies. The
workspace shows this page, the program's license and the full license text of every package built into the page
under Help > Licences and terms of use.

## Python packages (in the Docker image)

Each package's own license file is in its `.dist-info` folder in the image; `pip freeze` lists every package.

| Component | License |
|---|---|
| Open3D 0.19.0 | MIT |
| NumPy 2.4.6 | BSD-3-Clause AND 0BSD AND MIT AND Zlib AND CC0-1.0 |
| SciPy 1.17.1 | BSD-3-Clause |
| opencv-python-headless 5.1.0.95 | Apache 2.0 (see bundled native libraries below) |
| scikit-learn 1.9.1, pandas 3.1.2, joblib, threadpoolctl, click, Flask, Werkzeug, Jinja2, MarkupSafe, itsdangerous, psutil, idna, cloudpickle, python-dateutil, contourpy, cycler, kiwisolver, fastjsonschema, Pygments, IPython, traitlets, nbformat, comm, ipywidgets, widgetsnbextension, jupyterlab_widgets, jupyter_core, matplotlib-inline, prompt_toolkit, nest-asyncio | BSD (2- or 3-clause) |
| matplotlib 3.11.2 | matplotlib license (PSF-style) |
| Pillow 13.0.0 | MIT-CMU |
| plotly, dash, pydantic, pydantic_core, PyYAML, urllib3, attrs, jsonschema, jsonschema-specifications, referencing, rpds-py, narwhals, fonttools, pyparsing, pyquaternion, addict, ConfigArgParse, blinker, charset-normalizer, annotated-types, typing-inspection, jedi, parso, executing, pure_eval, stack-data, wcwidth, platformdirs, zipp, pip, wheel, setuptools | MIT |
| requests, retrying, tzdata, importlib_metadata, janus, lazy-importer, asttokens | Apache 2.0 |
| packaging | Apache 2.0 or BSD-2-Clause |
| typing_extensions | PSF-2.0 |
| pexpect, ptyprocess | ISC |
| certifi | MPL 2.0 |
| tqdm | MPL 2.0 and MIT |
| Test and lint tools in the image: pytest, pytest-timeout, pluggy, iniconfig, ruff | MIT |

## Native libraries and files bundled inside Python wheels

| Component | Comes with | License |
|---|---|---|
| FFmpeg (libavcodec, libavformat, libavutil, libswscale, libswresample) | opencv-python-headless | LGPL 2.1 or later |
| libvpx, libaom, libavif, libdav1d, libpng, OpenBLAS | opencv-python-headless | BSD-style (libpng: PNG Reference Library license) |
| libgfortran, libquadmath | opencv-python-headless | GCC runtime libraries: GPL 3 with the GCC Runtime Library Exception (libquadmath: LGPL 2.1) |
| TBB, libc++ | open3d | Apache 2.0 |
| Roboto font | open3d (`open3d/resources`) | Apache 2.0 |
| NVIDIA CUDA runtime (built into Open3D's CUDA module) | open3d | NVIDIA CUDA Toolkit EULA (redistributable components) |

The full license texts for OpenCV's bundled libraries are in the image at
`/usr/local/lib/python3.11/site-packages/cv2/LICENSE-3RD-PARTY.txt`.

**If you distribute the Docker image itself** (rather than this source code), the LGPL components above are shipped
as separate shared libraries, which is the arrangement the LGPL permits; include their license texts and make their
source available on request. Publishing this repository's source does not redistribute any of them.

## Browser workspace (bundled into `workspace.html`)

| Component | License |
|---|---|
| React 18.3.1, React DOM 18.3.1 | MIT |
| Mantine 8.3 (@mantine/core, @mantine/hooks) | MIT |
| Tabler Icons (@tabler/icons-react) | MIT |
| react-markdown 10, remark-gfm 4 and the unified, remark, micromark and mdast packages they use | MIT |
| @ungap/structured-clone | ISC |
| tslib | 0BSD |
| Feather icons (paths used inline) | MIT |

133 packages in all. Help > Licences and terms of use lists each with its version and full license text, read from
the package at build time. Two of them (react-remove-scroll-bar, use-composed-ref) declare MIT in their package
details but ship no license file. Build-only tools (Vite and its plugins) are not shipped in the page.

## Fonts (in `fonts/`, served by the workspace)

| Font | License |
|---|---|
| Oami, by Tommy Beemsterboer | SIL Open Font License 1.1, Reserved Font Name "Oami" (`fonts/OFL-Oami.txt`) |
| Exo 2.0 (Regular, Medium, SemiBold, Bold), by Natanael Gama | SIL Open Font License 1.1, Reserved Font Name "Exo" (`fonts/OFL-Exo2.txt`) |

The fonts are shipped unmodified, as the font files their authors released.

## Base image

`python:3.11.15-slim-bookworm` (Debian 12), plus the Debian packages listed in the `Dockerfile`; each carries its
usual Debian license, with its copyright file under `/usr/share/doc` in the image.
