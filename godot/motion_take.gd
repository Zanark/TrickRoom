extends RefCounted
## Fixed-size applied poses followed by a compact time index. Camera transforms are not samples.

const Store := preload("res://recording_store.gd")
const HEADER := 52
const MAX_SAMPLES := 1000000
const MAX_MS := 6 * 60 * 60 * 1000
const STALE_MS := 600
const GAP := {"mask": 0, "face": false, "lifetime": 0}

var path := ""
var kind := 0
var duration := 0
var error := ""
var times := PackedInt32Array()
var _file: FileAccess
var _rig: PackedByteArray
var _joints: int
var _shapes: int
var _stride: int
var _last_index := -1
var _cached: Dictionary = {}
var _has_motion := false


func _init(rig: String, joints: int, shapes: int) -> void:
	_rig = rig.hex_decode()
	_joints = joints
	_shapes = shapes
	_stride = 8 + 16 * joints + 4 * shapes + 24


func begin(root: String, source_kind: int) -> bool:
	kind = source_kind
	var folder := Store.reserve(root, "Takes", Store.KINDS[kind])
	if folder.is_empty():
		return false
	path = folder.path_join("Motion.trtake")
	_file = FileAccess.open(path + ".part", FileAccess.WRITE_READ)
	return _file != null and _file.store_buffer(_header())


func _header() -> PackedByteArray:
	var data := "TRT1".to_ascii_buffer()
	data.append_array(_rig)
	data.resize(HEADER)
	data.encode_u16(36, _joints)
	data.encode_u16(38, _shapes)
	data.encode_u32(40, kind)
	data.encode_u32(44, times.size())
	data.encode_u32(48, duration)
	return data


func append(ms: int, lifetime: int, pose: Dictionary, actor, garment) -> bool:
	if not times.is_empty() and ms <= times[-1]:
		return true
	if times.size() >= MAX_SAMPLES or ms < 0 or ms >= MAX_MS:
		return false
	if times.size() % 60 == 0 and not Store.has_space(path.get_base_dir()):
		return false
	var data := PackedByteArray()
	data.resize(_stride)
	if not pose.is_empty() and actor.visible and lifetime > 0:
		_has_motion = true
		data.encode_u32(0, pose.mask)
		data.encode_u16(4, mini(STALE_MS, lifetime))
		data[6] = int(pose.face)
		var offset := 8
		for i in _joints:
			# Read the applied bone, including any explicit synthetic step test.
			var q: Quaternion = actor.skeleton.get_bone_pose_rotation(actor.bones[i])
			data.encode_float(offset, q.x)
			data.encode_float(offset + 4, q.y)
			data.encode_float(offset + 8, q.z)
			data.encode_float(offset + 12, q.w)
			offset += 16
		for weight in pose.weights:
			data.encode_float(offset, weight)
			offset += 4
		var cloth: PackedVector3Array = garment.offsets()
		data[7] = int(not cloth.is_empty())
		for displacement in cloth:
			data.encode_float(offset, displacement.x)
			data.encode_float(offset + 4, displacement.y)
			data.encode_float(offset + 8, displacement.z)
			offset += 12
	if not _file.store_buffer(data):
		return false
	times.append(ms)
	return true


func finish(elapsed: int) -> bool:
	if not _has_motion:
		error = "No visible motion to save"
		close()
		return false
	if not _file.store_buffer(times.to_byte_array()):
		close()
		return false
	duration = clampi(elapsed, times[-1] + 1, MAX_MS)
	_file.seek(0)
	if not _file.store_buffer(_header()):
		close()
		return false
	return Store.publish(_file, path, HEADER + times.size() * (_stride + 4))


func close() -> void:
	if _file and _file.is_open():
		_file.close()


func open(root: String, filename: String) -> bool:
	error = "Incomplete or invalid motion take"
	if not Store.is_take(root, filename):
		return false
	_file = FileAccess.open(filename, FileAccess.READ)
	if not _file or _file.get_length() < HEADER:
		return false
	var data := _file.get_buffer(HEADER)
	if data.size() != HEADER or data.slice(0, 4) != "TRT1".to_ascii_buffer():
		return false
	if (data.slice(4, 36) != _rig or data.decode_u16(36) != _joints
			or data.decode_u16(38) != _shapes):
		error = "Different rig. Reopen with the matching character."
		return false
	kind = data.decode_u32(40)
	var count := data.decode_u32(44)
	duration = data.decode_u32(48)
	if (kind not in [1, 2, 3] or count < 1 or count > MAX_SAMPLES
			or duration < 1 or duration > MAX_MS
			or _file.get_length() != HEADER + count * (_stride + 4)):
		return false
	_file.seek(HEADER + count * _stride)
	times = _file.get_buffer(4 * count).to_int32_array()
	if times.size() != count or times[0] != 0 or times[-1] >= duration:
		return false
	for i in range(1, count):
		if times[i] <= times[i - 1]:
			return false
	path = filename
	error = ""
	return true


func at(ms: int) -> Dictionary:
	# Last sample at or before this instant. Never interpolate across a cut or tracking loss.
	if not error.is_empty() or times.is_empty():
		return {}
	ms = clampi(ms, 0, duration - 1)
	var index := times.bsearch(ms, false) - 1
	if index != _last_index:
		_file.seek(HEADER + index * _stride)
		_cached = _decode(_file.get_buffer(_stride))
		if _cached.is_empty():
			error = "Invalid pose in take"
			return {}
		_last_index = index
	if ms - times[index] >= _cached.lifetime:
		return GAP
	return _cached


func _decode(data: PackedByteArray) -> Dictionary:
	if data.size() != _stride:
		return {}
	var mask := data.decode_u32(0)
	var lifetime := data.decode_u16(4)
	if (mask >= 1 << _joints or lifetime > STALE_MS or data[6] > 1 or data[7] > 1
			or (mask == 0) != (lifetime == 0)):
		return {}
	if not mask:
		return GAP if data.count(0) == _stride else {}
	var offset := 8
	var rotations: Array[Quaternion] = []
	for i in _joints:
		var q := Quaternion(data.decode_float(offset), data.decode_float(offset + 4),
				data.decode_float(offset + 8), data.decode_float(offset + 12))
		if not q.is_finite() or absf(q.length_squared() - 1.0) > 0.002:
			return {}
		rotations.append(q.normalized())
		offset += 16
	var weights := data.slice(offset, offset + 4 * _shapes).to_float32_array()
	for weight in weights:
		if not is_finite(weight) or weight < 0 or weight > 1 or (not data[6] and weight != 0):
			return {}
	offset += 4 * _shapes
	var cloth := PackedVector3Array()
	if data[7]:
		for i in 2:
			var value := Vector3(data.decode_float(offset), data.decode_float(offset + 4),
					data.decode_float(offset + 8))
			if not value.is_finite() or value.length() > 0.02501:
				return {}
			cloth.append(value)
			offset += 12
	elif data.slice(offset).count(0) != 24:
		return {}
	return {"mask": mask, "face": bool(data[6]), "lifetime": lifetime,
			"rotations": rotations, "weights": weights, "cloth": cloth}
