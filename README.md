## STK-Katieca

Katieca's vehicle for SuperTuxKart. Katieca is the mascot of KatieCAD.
Overview

This repository contains the 3D model, textures, and build scripts for Katieca, a playable kart for SuperTuxKart. The kart is based on the KatieCAD mascot and can be imported directly into the game.

![Screenshot1](previews/gesicht_f1.png)
![Screenshot2](previews/vorne_schraeg_f150.png)
![Screenshot3](previews/vorne_schraeg_f1.png)
![Screenshot4](previews/hinten_schraeg_f11.png)

## Installation

1. Download the kart – either clone the repository:

```bash
git clone https://github.com/Merecete/STK-Katieca.git
```

or use the exported package from export/katieca/.

2. Install it in SuperTuxKart:

    Copy the katieca folder into SuperTuxKart's addon directory:

        Linux: ~/.local/share/supertuxkart/addons/karts/

        Windows: %APPDATA%\supertuxkart\addons\karts\

        macOS: ~/Library/Application Support/supertuxkart/addons/karts/

    Alternatively, install the kart as a ZIP via the in-game addon manager.

3. Launch the game and select Katieca from the kart selection menu.

## Building from Source

Requirements: Blender (see katieca.blend for the version) and Python 3.

```bash
# Generate textures
python make_textures.py

# Build and export the kart
python build_katieca.py
python export_katieca.py

# Render preview images (optional)
python render_preview.py
```
The finished kart will be placed in export/katieca/.
Previews

More images can be found in the previews/ folder.

## License

License information can be found in the LICENSE file as well as in licenses.txt for included third-party assets. Please respect the respective terms, especially when redistributing the kart or individual assets.
Contributing

Contributions are welcome! If you find a bug or would like to suggest improvements, please open an issue or submit a pull request.

## Acknowledgements

- KatieCAD for the Katieca mascot

- The SuperTuxKart team for the game and the kart format documentation

