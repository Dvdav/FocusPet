# Local character art packs

Validate your own or licensed artwork with `python -m focuspet.skin_pack PATH`. This offline command checks a folder without installing it. Place the validated folder inside `skins` beside `state.json`, then restart FocusPet. In Preferences choose the pack by its manifest name and save. Up to eight distinct local packs appear alongside the built-in characters. Give each pack a unique name. To remove it, delete its folder and restart. An unavailable selection falls back to the fox.

Save this UTF-8 manifest as `skin.json` beside the PNG files.

```json
{"version":1,"name":"Cloud","frames":{"idle":["cloud.png"],"walking":["step1.png","step2.png"]}}
```

The renderer uses idle when a state has no frames. Optional states are walking, climbing, dropping, landing, reminding, focus, resting and completed. The menu button belongs to the application. In static mode use the first frame. Movement timing and visibility remain user preferences.

Use a printable name of 1–64 characters and a manifest of up to 16 KiB. Each state takes 1–16 ordered filenames. Share frames across states freely within the 32 distinct frame limit. Use lowercase ASCII letters, digits, underscores or hyphens, followed by .png. Reference regular files directly inside the folder. The validator reads only the manifest and referenced frames.

Export matching dimensions up to 256 × 256, 8-bit RGBA, non-interlaced, with only IHDR, IDAT and IEND chunks. Strip optional metadata on export. Each frame may occupy up to 300 KiB and all referenced frames together up to 2 MiB.
