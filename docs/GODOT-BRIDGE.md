# Godot 4.x JSON bridge example

## Overview

The Python backend writes a numeric JSON file to a local path selected by the application. The GDScript example `godot_project/HEAAvatarReader.gd` polls that same path and applies each unseen state sequence to a preloaded `MeshInstance3D`. The bridge is file-based and local-only.

Godot's `MeshInstance3D` API provides `find_blend_shape_by_name()` and `set_blend_shape_value()`; `FileAccess` reads the state file, and `JSON.parse_string()` parses its content. See the official Godot 4.5 documentation for [MeshInstance3D](https://docs.godotengine.org/en/4.5/classes/class_meshinstance3d.html), [FileAccess](https://docs.godotengine.org/es/4.x/classes/class_fileaccess.html) and [JSON](https://docs.godotengine.org/es/4.x/classes/class_json.html).

## Setup

1. Open an existing Godot 4.x project and import an avatar asset whose license has been reviewed.
2. Ensure its MeshInstance3D contains blend shapes with names used by HEA (`smile`, `frown`, `brow_raise`, `brow_lower`, `eye_wide`, `mouth_open`, `mouth_wide`, `mouth_round`, `mouth_press`).
3. Copy `HEAAvatarReader.gd` into the project and attach it to a Node.
4. Assign the avatar's MeshInstance3D in the inspector.
5. Set `state_file_path` to the same local JSON file configured in Python. An absolute path may be used; alternatively, configure both applications to share a known data directory.
6. Run the Godot scene. The reader checks the file every 100 ms by default and only applies sequence numbers newer than the last applied sequence.

## Security and behavior

The script validates file size, JSON object type, schema version, sequence and numeric value types. It clamps blend-shape weights to `[0, 1]` and ignores names that do not exist on the mesh. It does not parse scripts, load remote resources, execute commands, access audio devices or play sound. The Python bridge writes a bounded file atomically and with permissions `0600` by default on POSIX systems.

## Known limitations

- The GDScript is provided as an integration example; this release's Python CI does not run a Godot engine.
- The example applies blend shapes, not bone retargeting or full VRM humanoid expressions.
- Pose metadata is present in JSON but is not applied by this sample script.
- Viseme cue timings must come from an external source; the bridge does not estimate phonemes.
- Godot versions and imported assets may expose different shape names and must be mapped explicitly.
