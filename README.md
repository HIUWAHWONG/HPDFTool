# HPDFTool

A lightweight, offline, open-source desktop GUI wrapper for everyday PDF tasks, built for speed, simplicity, and strict layout fidelity.

## Key Features
- **Lossless Merge & Split**: Combine multiple PDFs or extract specific page ranges (`1-3, 5`) using native PDF object copying, preserving vector fonts, exact page dimensions, hyperlinks, and bookmarks.
- **Page Management**: Rotate (90°/180°/270°) or delete pages cleanly.
- **Safe Compression**: Optimize redundant PDF objects without degrading text sharpness.
- **Quick Preview & Text Extraction**: Inspect pages and copy plain text locally.
- **Basic Security**: Add or remove document open passwords.

## Privacy & Offline Guarantee
All files are processed 100% locally on your machine. No documents, metadata, or usage telemetry are ever uploaded or transmitted over the network.

## Open-Source Attributions & License
This project is free and open-source software licensed under the **GNU Affero General Public License v3.0 (AGPL-3.0)** (see `LICENSE` for full terms).

HPDFTool acts as a graphical user interface wrapper built upon the following open-source projects:
- **PyMuPDF (`fitz`)**: Licensed under GNU AGPL-3.0
- **Python & Tkinter**: Licensed under the Python Software Foundation License

The in-app **About & licenses** dialog lists these projects and the source repository.

## Disclaimer
"PDF" refers to the open Portable Document Format standard (ISO 32000). This project is an independent open-source utility and is not affiliated with, endorsed by, or associated with any commercial software vendor.

## Running from Source
```bash
pip install pymupdf pillow
python HPDFTool.py
```
Optional: `pip install tkinterdnd2` enables drag-and-drop. Without it, the app works normally and files are added with the buttons.

## Building a Windows Executable
Double-click `build_exe.bat`. The output is `dist\HPDFTool.exe`.
