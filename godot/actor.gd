@tool
extends Node3D
## Bind once to the actual rig. Neither camera is an input to this node.

const PARTIAL := preload("res://region.gdshader")

var skeleton: Skeleton3D
var bones := PackedInt32Array()
var shapes: Array[Dictionary] = []
var _surfaces: Array[Dictionary] = []
var _mask := 0


func _ready() -> void:
	if not Engine.is_editor_hint():
		hide()
		return
	var setting := OS.get_environment("TRICKROOM_STAGE")
	var config = JSON.parse_string(setting) if not setting.is_empty() else {
		"file": ProjectSettings.globalize_path("res://").path_join(
			"../examples/blender/TrickRoom-Conformance.glb").simplify_path(),
		"sha256": "419656b629d3356cdb8685ff55d1519d5a8681d24d3bf475945a3510e1de721d",
	}
	if not config is Dictionary or not config.has_all(["file", "sha256"]):
		push_warning("Invalid preview settings. Reopen with Open-Godot-Editor.cmd.")
		return
	var preview := _load_character(config.file, config.sha256)
	if not preview:
		push_warning("Cannot preview this GLB. Reopen with Open-Godot-Editor.cmd.")
		return
	# Godot's automatic ImporterMesh conversion is registered for games, not the editor.
	for source in preview.find_children("*", "ImporterMeshInstance3D", true, false):
		var display := MeshInstance3D.new()
		display.mesh = source.mesh.get_mesh()
		display.skin = source.skin
		display.skeleton = source.skeleton_path
		display.transform = source.transform
		source.get_parent().add_child(display)
	# No edited-scene owner: saving the room must never serialize private artwork.
	preview.name = "UntrackedRestPreview"
	add_child(preview, false, Node.INTERNAL_MODE_BACK)
	for rig in preview.find_children("*", "Skeleton3D", true, false):
		rig.reset_bone_poses()


func _load_character(path: String, digest: String) -> Node3D:
	var file := FileAccess.open(path, FileAccess.READ)
	if not file or file.get_length() > 64 * 1024 * 1024:
		return null
	var bytes := file.get_buffer(file.get_length())
	file.close()
	var hash := HashingContext.new()
	hash.start(HashingContext.HASH_SHA256)
	hash.update(bytes)
	if hash.finish().hex_encode() != digest:
		return null
	var document := GLTFDocument.new()
	var state := GLTFState.new()
	state.create_animations = false
	state.set_handle_binary_image(GLTFState.HANDLE_BINARY_EMBED_AS_UNCOMPRESSED)
	if document.append_from_buffer(bytes, "", state) != OK:
		return null
	return document.generate_scene(state) as Node3D


func bind_character(config: Dictionary, definition: Dictionary) -> String:
	visible = false
	var actor := _load_character(config.file, config.sha256)
	if not actor:
		return "Missing, changed or unreadable GLB. Restart the stage."
	add_child(actor)
	var rigs := actor.find_children("*", "Skeleton3D", true, false)
	if rigs.size() != 1 or not actor.find_children("*", "Camera3D", true, false).is_empty():
		return "Expected one skeleton and no cameras"
	skeleton = rigs[0]
	if not skeleton.global_transform.is_equal_approx(global_transform):
		return "Apply the armature transform before export"
	skeleton.reset_bone_poses()
	var by_bone := PackedInt32Array()
	by_bone.resize(skeleton.get_bone_count())
	by_bone.fill(-1)
	for node in definition.nodes:
		var bone := skeleton.find_bone(node.name)
		if bone < 0 or by_bone[bone] >= 0:
			return "Missing or duplicate joint: " + node.name
		var parent := skeleton.get_bone_parent(bone)
		var expected := int(node.parent)
		if expected >= 0:
			if expected >= bones.size() or parent != bones[expected]:
				return "Parent mismatch: " + node.name
		elif parent >= 0 and not skeleton.get_bone_global_rest(parent).is_equal_approx(Transform3D.IDENTITY):
			return "Root must be at the origin"
		var rest := skeleton.get_bone_rest(bone)
		var p: Array = node.position
		var q: Array = node.rotation
		var r := Quaternion(q[0], -q[1], -q[2], q[3]).normalized()
		if (rest.origin.distance_to(Vector3(-p[0], p[1], p[2])) > 0.0001
				or absf(rest.basis.get_rotation_quaternion().dot(r)) < 0.99999
				or not rest.basis.get_scale().is_equal_approx(Vector3.ONE * node.scale[0])):
			return "Rest transform mismatch: " + node.name
		by_bone[bone] = bones.size()
		bones.append(bone)
	var meshes := actor.find_children("*", "MeshInstance3D", true, false)
	for mesh in meshes:
		if not mesh.skin or mesh.get_node_or_null(mesh.skeleton) != skeleton:
			return "An imported mesh is not skinned to the pose rig"
		if not _prepare_masks(mesh, by_bone):
			return "Unsupported skin weights, bind or material"
	for i in definition.morphs.size():
		var hits := 0
		for mesh in meshes:
			var shape: int = mesh.find_blend_shape_by_name(definition.morphs[i].name)
			if shape >= 0:
				shapes.append({"mesh": mesh, "shape": shape, "channel": i})
				mesh.set_blend_shape_value(shape, 0.0)
				hits += 1
		if hits == 0:
			return "Missing face shape: " + definition.morphs[i].name
	return ""


func _prepare_masks(mesh: MeshInstance3D, by_bone: PackedInt32Array) -> bool:
	# Skin slots, skeleton indices and wire order are three different namespaces.
	var roles := PackedInt32Array()
	for slot in mesh.skin.get_bind_count():
		var bone := mesh.skin.get_bind_bone(slot)
		if bone < 0 or bone >= by_bone.size():
			return false
		roles.append(by_bone[bone])
	for surface in mesh.mesh.get_surface_count():
		var original := mesh.get_active_material(surface) as StandardMaterial3D
		var arrays := mesh.mesh.surface_get_arrays(surface)
		var joints: PackedInt32Array = arrays[Mesh.ARRAY_BONES]
		var weights: PackedFloat32Array = arrays[Mesh.ARRAY_WEIGHTS]
		var count: int = arrays[Mesh.ARRAY_VERTEX].size()
		if not original or count == 0 or joints.size() != count * 4 or weights.size() != joints.size():
			return false
		var lut := PackedByteArray()
		var rows := ceili(count / 1024.0)
		lut.resize(rows * 1024)
		var used := 0
		for vertex in count:
			var best := vertex * 4
			for j in range(best + 1, best + 4):
				if weights[j] > weights[best]:
					best = j
			var slot := joints[best]
			if slot < 0 or slot >= roles.size() or roles[slot] < 0 or weights[best] <= 0.0:
				return false
			lut[vertex] = roles[slot]
			used |= 1 << roles[slot]
		var image := Image.create_from_data(1024, rows, false, Image.FORMAT_R8, lut)
		var partial := ShaderMaterial.new()
		partial.shader = PARTIAL
		partial.set_shader_parameter("roles", ImageTexture.create_from_image(image))
		partial.set_shader_parameter("base_map", original.albedo_texture)
		partial.set_shader_parameter("tint", original.albedo_color)
		partial.set_shader_parameter("roughness", original.roughness)
		_surfaces.append({"mesh": mesh, "index": surface, "material": partial, "used": used})
	return true


func apply(frame: Dictionary) -> void:
	if frame.mask == 0:
		clear()
		return
	for i in bones.size():
		if frame.mask & (1 << i):
			skeleton.set_bone_pose_rotation(bones[i], frame.rotations[i])
		else:
			skeleton.reset_bone_pose(bones[i])
	for item in shapes:
		item.mesh.set_blend_shape_value(item.shape, frame.weights[item.channel])
	if _mask != frame.mask:
		_mask = frame.mask
		for surface in _surfaces:
			if (_mask & surface.used) == surface.used:
				surface.mesh.set_surface_override_material(surface.index, null)
			else:
				surface.material.set_shader_parameter("tracked", _mask)
				surface.mesh.set_surface_override_material(surface.index, surface.material)
	visible = true


func clear() -> void:
	if not visible:
		return
	visible = false
	_mask = 0
	skeleton.reset_bone_poses()
	for item in shapes:
		item.mesh.set_blend_shape_value(item.shape, 0.0)
