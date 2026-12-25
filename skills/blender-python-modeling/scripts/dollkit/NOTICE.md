# DollKit 1.0.0 (vendored module)

Source [king78122/dollkit](https://github.com/king78122/dollkit/tree/43263bebbb1e761cf76a42072c9b023ded9eeb26), [MIT](LICENSE). Upstream scripts and twelve technical notes are included. The original workflow is integrated into the existing modeling entry. Local changes cover optional image imports, background startup, scoped package checks, full collision-volume cache keys, explicit sampling, fix destinations and navigation. Adapter, evaluated checks and project contracts live outside the upstream module.

## Upstream third-party notice (applies to DollKit only)

This repository contains only its own source code, texts and pictures. It ships no third-party code, no models and no motion data. Both examples draw their own concept sheets.

`setup.sh` / `setup.ps1` download the following packages from [PyPI](https://pypi.org) to your computer. They keep their own licences:

| Package | Used for | Licence (as stated by the package) |
|---|---|---|
| [Blender](https://www.blender.org/about/license/) or [`bpy`](https://pypi.org/project/bpy/) | modelling, rendering, export | GPL-3.0 |
| [`numpy`](https://pypi.org/project/numpy/) | arithmetic | BSD-3-Clause (bundled parts: 0BSD, MIT, Zlib, CC0-1.0) |
| [`scipy`](https://pypi.org/project/scipy/) | curves, distance fields | BSD-3-Clause |
| [`opencv-python-headless`](https://pypi.org/project/opencv-python-headless/) | pictures | Apache-2.0 (its wheels bundle FFmpeg under LGPL-2.1) |
| [`trimesh`](https://pypi.org/project/trimesh/) | ray casting helper | MIT |
| [`embreex`](https://pypi.org/project/embreex/) | faster shading (optional) | BSD-2-Clause; bundles Intel Embree, Apache-2.0 |
| [`ziglang`](https://pypi.org/project/ziglang/) | C compiler, only fetched when no gcc, clang or cl is found | MIT |

`pip` may add the packages these depend on; `bpy` in particular brings a few, such as requests and cattrs.

## About Blender and the MIT licence

The scripts call Blender's Python API. [Blender's licence page](https://www.blender.org/about/license/) asks that published scripts which use this API are shared under a GPL-compliant licence. The MIT licence used here (called the Expat licence by the FSF) is on the [FSF's list of GPL-compatible licences](https://www.gnu.org/licenses/license-list.html#Expat): you may combine this code with GPL code and pass the combination on under the GPL.

The models, textures and pictures you make with the toolkit are yours; neither Blender's licence nor this one covers them. Your drawing may belong to somebody else, though: check that you are allowed to turn it into a model.

This is a summary, not legal advice.
