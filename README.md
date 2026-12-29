# DesktopColorOrganizer

A Windows 11 desktop application prototype that scans desktop shortcuts, extracts their icons, analyzes dominant icon colors, and displays deterministic color groups in a PySide6 preview.

The project also contains a read-only desktop snapshot adapter, a pure grid-layout planner, and a snapshot restoration service. These layout modules are under development; the preview currently does not move desktop icons.

## Current capabilities

- Scan the first level of the current user's desktop and the public desktop for `.lnk` files.
- Resolve shortcut targets, icon locations, icon indexes, and environment variables.
- Extract native Windows icons with fallbacks and convert them to RGBA images.
- Calculate alpha-weighted color palettes and dominant RGB, CIELAB, and hexadecimal colors.
- Group similar colors using CIEDE2000 distances and agglomerative clustering.
- Display icons, color details, palettes, and groups in a desktop preview.
- Capture desktop Shell item identities, coordinates, view flags, icon spacing, and display topology without moving items.
- Plan collision-free grouped layouts independently of Windows APIs.
- Restore snapshots through `IFolderView` with read-back verification and failure rollback. Restoration is covered by mocked tests, but its real Windows write path still requires validation in a dedicated test account or virtual machine.

## Requirements

- Windows 11 with a normal interactive desktop session
- 64-bit Python 3.12 or newer
- Windows Explorer running for Shell integration tests

Administrator privileges are not required.

## Install

Open PowerShell in the project directory, or clone the repository first:

```powershell
git clone https://github.com/voidseeker2025/colorOrganizer.git
cd colorOrganizer
```

Create a virtual environment and install the application with development dependencies:

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -e ".[dev]"
```

If PowerShell activation is restricted, you can run `.venv\Scripts\python.exe` directly instead of activating the environment.

## Run the preview

With the virtual environment activated:

```powershell
python -m desktop_color_organizer.main
```

Or without activation:

```powershell
.\.venv\Scripts\python.exe -m desktop_color_organizer.main
```

Select **Scan desktop**. The preview scans shortcuts, extracts icons, analyzes colors, and displays the resulting groups. Close the window to exit.

The preview performs no desktop positioning or view-flag changes.

## Run tests

Run the complete suite in a normal Windows desktop session:

```powershell
python -m pytest
```

Run only isolated unit tests:

```powershell
python -m pytest tests/unit
```

Run Windows integration tests explicitly:

```powershell
python -m pytest -m integration
```

The current integration tests extract icons and capture a real desktop snapshot. The snapshot test saves JSON only in pytest's temporary directory and verifies that item positions remain unchanged. It does not invoke the restoration write path.

For automated Qt runs, disable window display while keeping the Windows integration tests in an interactive desktop session:

```powershell
$env:QT_QPA_PLATFORM = "offscreen"
python -m pytest
Remove-Item Env:QT_QPA_PLATFORM
```

## Quality checks

```powershell
python -m ruff check .
python -m ruff format --check .
python -m mypy
```

To format Python files automatically:

```powershell
python -m ruff format .
```

## Project structure

```text
src/desktop_color_organizer/
├── desktop_scanner.py       # Desktop and shortcut discovery
├── icon_extractor.py        # Native icon extraction and RGBA conversion
├── color_analyzer.py        # Dominant colors and palettes
├── grouping/                # CIEDE2000 clustering and stable ordering
├── preview_window.py        # PySide6 visual preview
├── layout/
│   ├── planner.py           # Pure grid-layout calculation
│   ├── snapshot.py          # Versioned atomic JSON snapshots
│   ├── service.py           # Restore, verification, and rollback
│   └── windows/             # IFolderView and display adapters
└── main.py                  # Application entry point

tests/
├── unit/                    # Isolated logic and COM-boundary tests
├── ui/                      # Qt preview tests
├── integration/             # Real Windows icon and read-only Shell tests
└── fixtures/
```

## Layout safety status

The application uses the supported Shell COM interfaces `IFolderView` and `IFolderView2`. It does not use cross-process `SysListView32` memory manipulation.

Before enabling layout writes in the UI, validate restoration in a dedicated Windows 11 test account or virtual machine. The required scenarios include automatic arrangement, grid alignment, Explorer restart, missing or renamed shortcuts, display topology changes, and failure rollback. Do not run experimental layout-write tests against a daily-use desktop.
