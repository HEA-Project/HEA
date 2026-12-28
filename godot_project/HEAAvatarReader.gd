extends Node
class_name HEAAvatarReader

## Reads HEA's local numeric JSON snapshot and applies blend shapes to a Godot 4.x MeshInstance3D.
## This script does not access a microphone, play audio, load remote resources or execute commands.

@export var avatar_mesh: MeshInstance3D
@export_file("*.json") var state_file_path: String = ""
@export_range(0.02, 2.0, 0.01) var poll_interval_seconds: float = 0.10
@export_range(1024, 1048576, 1024) var max_state_bytes: int = 65536

var _elapsed_seconds: float = 0.0
var _last_sequence: int = 0


func _process(delta: float) -> void:
    _elapsed_seconds += delta
    if _elapsed_seconds < poll_interval_seconds:
        return
    _elapsed_seconds = 0.0
    _read_state_file()


func _read_state_file() -> void:
    if avatar_mesh == null or avatar_mesh.mesh == null or state_file_path.is_empty():
        return
    if not FileAccess.file_exists(state_file_path):
        return

    var file := FileAccess.open(state_file_path, FileAccess.READ)
    if file == null:
        push_warning("HEA avatar state file could not be opened.")
        return
    if file.get_length() <= 0 or file.get_length() > max_state_bytes:
        file.close()
        push_warning("HEA avatar state file is empty or exceeds the configured size limit.")
        return

    var raw_json := file.get_as_text()
    file.close()
    var parsed: Variant = JSON.parse_string(raw_json)
    if typeof(parsed) != TYPE_DICTIONARY:
        push_warning("HEA avatar state JSON is not an object.")
        return

    var payload: Dictionary = parsed
    var schema_value: Variant = payload.get("schema_version", -1)
    var sequence_value: Variant = payload.get("sequence", -1)
    if typeof(schema_value) != TYPE_INT or schema_value != 1:
        push_warning("Unsupported HEA avatar state schema.")
        return
    if typeof(sequence_value) != TYPE_INT or sequence_value <= _last_sequence:
        return

    var shapes_value: Variant = payload.get("blend_shapes", {})
    if typeof(shapes_value) != TYPE_DICTIONARY:
        push_warning("HEA blend_shapes field is not an object.")
        return

    var applied_count := 0
    for shape_name in shapes_value:
        if typeof(shape_name) != TYPE_STRING:
            continue
        var raw_value: Variant = shapes_value[shape_name]
        if typeof(raw_value) != TYPE_FLOAT and typeof(raw_value) != TYPE_INT:
            continue
        var weight := clampf(float(raw_value), 0.0, 1.0)
        var blend_shape_index := avatar_mesh.find_blend_shape_by_name(StringName(shape_name))
        if blend_shape_index >= 0:
            avatar_mesh.set_blend_shape_value(blend_shape_index, weight)
            applied_count += 1

    _last_sequence = sequence_value
    if applied_count == 0:
        push_warning("HEA state was read, but no matching blend-shape names were found on the avatar mesh.")
