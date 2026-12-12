# GCodeProducer

Python/PyQt6 application that produces G-code from STL models (and images, as
height maps) for **3D printers, CNC routers and mills (3-axis, two-sided and
4-axis) and lasers (flat and rotary)**, with a desktop interface and
command-line tools.

![GCodeProducer Preview: a cat paw relief finished by a Contour after a Pocket (CAM 3D), a printed pen holder cut away at a layer (FDM), a bar turned on the A axis (CAM 4D) and an image burnt by depth (Laser 3D)](docs/pictures/readme-collage.jpg)

## Workflows

Choose one in the **Workflow** box; each offers the machines of its kind.

| Workflow | What it makes | Guide |
|---|---|---|
| **FDM** | Prints: walls, shells, infill, supports, skirt/brim | [FDM guide](docs/fdm/README.md) |
| **CAM 3D** | Three-axis machining: Pocket, Profile, Drill, Contour | [CAM guide](docs/cam/README.md) |
| **CAM 3D 2Sided** | The same, from the top and then with the stock turned over | [Two-sided machining](docs/cam/two-sided.md) |
| **CAM 4D** | The stock turns about A or B: Contour round the part, Pocket held at an angle, rods on the axis as holding tabs | [4-axis machining](docs/cam/four-axis.md) |
| **Laser 3D** | Engraving and cutting with a beam: Profile, Pocket, Contour (a relief or an image burnt by intensity) | [Laser work](docs/cam/laser.md) |
| **Laser 4D** | A Contour burnt round turning material | [Laser work](docs/cam/laser.md#laser-4d) |

## Features

- **Prepare and Preview:** several models on the plate, placement, rotation and
  scaling, layer inspection, Color by (feature, speed, layer, operation, tool
  engagement, laser power), linked G-code selection and a playback bar.
- **Images as height maps:** a PNG, JPEG, BMP or GIF becomes a relief to
  machine or burn.
- **FDM:** walls, shells, infill, skirt/brim, automatic and editable supports,
  retraction, reusable process presets, and [printing by layer or by model](docs/fdm/layers.md#print-order).
- **CAM:** tool-change trees of Pocket, Profile, Drill and Contour; Pocket
  straight down or limited by the model; Contour following the surface, and
  after other operations taking a depth of cut off what they left;
  wall-parallel, raster, spiral or adaptive clearing; picked or drawn
  geometry, linked depths, leads, cutting direction and engagement feeds.
- **CAM 4D:** a Contour spiralling round the part, Pocket held at an angle,
  holding tabs as rods on the axis, the turning stock checked and shown.
- **Laser:** the beam as the tool, power by the depth of the model under it,
  air assist, and the material shown burnt away (flat or turning).
- **Stock, safety and cutting data:** Auto stock, material checks, tool
  shank/holder/spindle reach, holding tabs; six machining materials, RPM and
  feed coupled by chip load, manual unlocks.
- **Libraries:** machines (FDM, CAM, laser), materials, nozzles, tools and a
  tool catalogue, with export and import.
- **Also:** shared undo/redo, a Messages dock (each slice ends with its time,
  operations, lines and machine time), G-code templates, background
  computation, plugins and a CLI.

Nothing it writes is qualified on a machine: times are estimates and the
material shown is a replay of the program. Check a program on your machine (or
a simulator of your own) before cutting.

## Run

Requires **Python 3.10+** and an OpenGL-capable desktop for the GUI.

```bash
python -m pip install -e .
python -m gcodeproducer gui
```

On Windows, you can also launch `GCodeProducer.bat`.
For setup and first-job instructions, see [Getting started](docs/getting-started.md).

## Documentation

**[Open the documentation index →](docs/README.md)**

All detailed instructions live in the **`docs/` folder**. Follow the links on
GitHub, or open `docs/README.md` in a Markdown viewer/editor locally. No website
build or network connection is required to read the local files.

| Topic | Guide |
|---|---|
| Interface, placement, preview, shortcuts | [Using the GUI](docs/gui.md) |
| Libraries, settings ownership, saved state | [Profiles and persistence](docs/profiles-and-state.md) |
| FDM processes and settings | [FDM guide](docs/fdm/README.md) |
| CAM tools, operations, selections, depths | [CAM guide](docs/cam/README.md) |
| Two-sided, 4-axis and laser work | [Two-sided](docs/cam/two-sided.md), [4-axis](docs/cam/four-axis.md), [Laser](docs/cam/laser.md) |
| Stock allocation and collision-check limits | [Stock and safety](docs/cam/stock-and-safety.md) |
| Start/end G-code and variables | [Templates](docs/gcode-templates.md) |
| Commands and examples | [CLI](docs/cli.md) |
| What changed in each build | [Changelog](CHANGELOG.md) |
| Exact defaults, ranges, and choices | [Settings reference](docs/reference/README.md) |
| Problems and current limitations | [Troubleshooting](docs/troubleshooting.md) |
| Architecture, plugins, documentation maintenance | [Development](docs/development.md) |

## License

[GPL-3.0-or-later](LICENSE). Uses PyQt6 (GPL v3).
