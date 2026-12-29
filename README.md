# HPDFTool Pro - Offline PDF Toolkit

[![Latest Release](https://img.shields.io/github/v/release/HIUWAHWONG/HPDFTool)](https://github.com/HIUWAHWONG/HPDFTool/releases/latest)
[![Downloads](https://img.shields.io/github/downloads/HIUWAHWONG/HPDFTool/total)](https://github.com/HIUWAHWONG/HPDFTool/releases)
[![License: AGPL v3](https://img.shields.io/badge/License-AGPL_v3-blue.svg)](LICENSE)
![Platform: Windows](https://img.shields.io/badge/platform-Windows-0078D6)

A lightweight, offline, open-source desktop GUI wrapper for everyday PDF tasks, built with Python and Tkinter. It is designed for speed, simplicity, and strict layout fidelity.

---

## ⬇️ Download

Get the latest Windows build from the **[Releases page](https://github.com/HIUWAHWONG/HPDFTool/releases/latest)**:

* **`.zip`**: opens natively in Windows. Extract it and run the `.exe`.
* **`.7z`**: a smaller download that needs [7-Zip](https://www.7-zip.org/) to extract.

No installation or Python is needed. Windows SmartScreen may warn on first launch because the executable is not code-signed yet; choose **More info → Run anyway**.

---

## 🚀 Key Features

1. **📝 Text Editor**
   * Click text on a page to edit it in place. Choose the **Line**, **Span**, or **Paragraph** editing unit.
   * **Auto-shrink long text** keeps edited text inside its original box. **Cover text on image backgrounds** wipes the original text using sampled background colors.
   * **Fallback font...** lets you pick a font for characters the original font cannot show.
   * **Find & Replace** runs across all pages at once.

2. **📋 Select & Copy**
   * Drag an area or click a paragraph to select text.
   * **Merge paragraph line breaks** removes hard line breaks when copying. **Copy page**, **Copy all**, and auto-copy on selection are also available.

3. **🔀 Merge PDFs**
   * Combine files in the order shown. Use **Move up** / **Move down**, or drag rows to reorder.
   * Password-protected inputs prompt for their password at merge time.

4. **✂️ Split & Extract**
   * Extract page ranges such as `1-3, 5, 8-`, or save each page as its own PDF.

5. **🔄 Rotate & Delete Pages**
   * Rotate a page range by 90°, 180°, or 270° clockwise, or delete it.

6. **🗜️ Compress**
   * Removes redundant objects. Text and vector graphics are not changed.
   * Optional: downsample images above 200 DPI to 150 DPI. This step is lossy.

7. **🎨 Watermark**
   * Text watermark with font size, angle, opacity, color, and optional tiling.
   * The preview updates as you change settings.

8. **🖼️ Pages to Images**
   * Export each complete page as PNG or JPG at 72 to 400 DPI.

9. **🔒 Security**
   * **Encrypt PDF** sets an AES-256 open password.
   * **Unlock PDF** saves an unlocked copy of a protected PDF.

**Other:** PDF operations run in the background with a status bar, so the window stays responsive. Drag-and-drop loads PDF files into the current tool when `tkinterdnd2` is installed.

---

## 🧭 Fidelity and Privacy

* Merge, split, and rotate/delete copy pages natively with PyMuPDF. Pages are not rasterized. Merge keeps links, annotations, form fields, and bookmarks.
* All files are processed locally. HPDFTool does not send documents, metadata, or usage data over the network.

---

## 📦 Running from Source

```bash
git clone https://github.com/HIUWAHWONG/HPDFTool.git
cd HPDFTool
pip install pymupdf pillow
python HPDFTool.py
```

Optional: `pip install tkinterdnd2` enables drag-and-drop. Without it the app works normally.

### ⌨️ Keyboard Shortcuts (Text Editor)
* `Ctrl + O`: Open a PDF.
* `Ctrl + S`: Save edits as a new file.
* `Ctrl + Z`: Undo the last text edit.

---

## 🔨 Building a Windows Executable

Double-click `build_exe.bat`, or drag a `.py` file onto it, to build a single-file `dist\HPDFTool.exe` with no console window. Place an `app.ico` file next to the script to use it as the icon.

---

## 📄 License & Open-Source Attributions

HPDFTool is free and open-source software licensed under the **GNU Affero General Public License v3.0 or later (AGPL-3.0-or-later)**. See the [LICENSE](LICENSE) file for the full terms.

HPDFTool is built on the following open-source projects:

* **PyMuPDF (`fitz`)**: GNU AGPL-3.0. A commercial license is also available from Artifex.
* **Pillow**: HPND license.
* **Python and Tkinter**: Python Software Foundation License.
* **tkinterdnd2** (optional drag-and-drop): MIT license.

Because the application links to PyMuPDF, HPDFTool and any modified versions you distribute must also be released under the AGPL with their source code available. The in-app **About & licenses** dialog lists these projects and links to this repository.

"PDF" refers to the open Portable Document Format standard (ISO 32000). This project is an independent open-source utility and is not affiliated with, endorsed by, or associated with any commercial software vendor.
