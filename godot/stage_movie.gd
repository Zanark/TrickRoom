extends Node
## An explicit, HUD-free view of the same 3D world. No capture of the desktop or input device.

const Store := preload("res://recording_store.gd")
const FPS := 30
const SIZE := Vector2i(1280, 720)
const HEADER := 224

class JPEGFrame:
	var slot: int
	var task: int
	var bytes: PackedByteArray

	func compress(image: Image) -> void:
		bytes = image.save_jpg_to_buffer(0.90)


var active := false
var folder := ""
var error := ""
var frames := 0
var encoded := 0
var started := 0
var elapsed := 0
var _view: SubViewport
var _preview: TextureRect
var _lens: Camera3D
var _cameras
var _file: FileAccess
var _part := 0
var _part_limit := 1900000000
var _path := ""
var _index := PackedInt32Array()
var _pending: Array[JPEGFrame] = []
var _slot := -1
var _previous := PackedByteArray()


func begin(root: String, label: String, cameras) -> bool:
	if active or DisplayServer.get_name() == "headless":
		return false
	folder = Store.reserve(root, "Videos", label)
	if folder.is_empty():
		return false
	_part = 0
	if not _open_part():
		return false
	error = ""
	frames = 0
	encoded = 0
	elapsed = 0
	_cameras = cameras
	_view = SubViewport.new()
	_view.size = SIZE
	_view.gui_disable_input = true
	_view.render_target_update_mode = SubViewport.UPDATE_ALWAYS
	_view.world_3d = cameras.get_world_3d()
	_lens = Camera3D.new()
	_view.add_child(_lens)
	add_child(_view)
	_lens.make_current()
	# Display the clean render under the normal HUD instead of drawing the rig twice.
	_preview = TextureRect.new()
	_preview.mouse_filter = Control.MOUSE_FILTER_IGNORE
	_preview.expand_mode = TextureRect.EXPAND_IGNORE_SIZE
	_preview.texture = _view.get_texture()
	get_viewport().add_child(_preview)
	_preview.set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)
	get_viewport().disable_3d = true
	started = Time.get_ticks_msec()
	active = true
	RenderingServer.frame_pre_draw.connect(_prepare)
	RenderingServer.frame_post_draw.connect(_capture)
	return true


func _prepare() -> void:
	while not _pending.is_empty() and WorkerThreadPool.is_task_completed(_pending[0].task):
		_drain()
	if not error.is_empty():
		return
	_slot = floori((Time.get_ticks_msec() - started) * FPS / 1000.0)
	var camera: Camera3D = _cameras.current()
	_lens.global_transform = camera.global_transform
	_lens.keep_aspect = camera.keep_aspect
	_lens.cull_mask = camera.cull_mask
	_lens.environment = camera.environment
	_lens.attributes = camera.attributes
	_lens.h_offset = camera.h_offset
	_lens.v_offset = camera.v_offset
	match camera.projection:
		Camera3D.PROJECTION_PERSPECTIVE:
			_lens.set_perspective(camera.fov, camera.near, camera.far)
		Camera3D.PROJECTION_ORTHOGONAL:
			_lens.set_orthogonal(camera.size, camera.near, camera.far)
		Camera3D.PROJECTION_FRUSTUM:
			_lens.set_frustum(camera.size, camera.frustum_offset, camera.near, camera.far)


func _capture() -> void:
	if _slot < frames or not error.is_empty() or _pending.size() >= 2:
		return
	if not _pending.is_empty() and _pending[-1].slot >= _slot:
		return
	var image := _view.get_texture().get_image()
	if not image or image.get_size() != SIZE:
		error = "Video readback failed"
		return
	# At most two detached images. Keep file I/O in slot order on the main thread.
	var frame := JPEGFrame.new()
	frame.slot = _slot
	frame.task = WorkerThreadPool.add_task(frame.compress.bind(image))
	_pending.append(frame)


func _drain() -> void:
	var frame: JPEGFrame = _pending.pop_front()
	WorkerThreadPool.wait_for_task_completion(frame.task)
	var jpeg := frame.bytes
	if jpeg.is_empty():
		error = "Video compression failed"
		return
	encoded += 1
	# Slow rendering repeats the last visible frame rather than shortening the action.
	_fill_until(frame.slot, jpeg if _previous.is_empty() else _previous)
	if error.is_empty():
		_write_frame(jpeg)
	_previous = jpeg


func _fill_until(end: int, image: PackedByteArray) -> void:
	if end - frames > FPS * 2:
		error = "Video stopped after a render stall"
		return
	while frames < end and error.is_empty():
		_write_frame(image)


func _open_part() -> bool:
	_part += 1
	_path = folder.path_join("Shot-%03d.avi" % _part)
	if FileAccess.file_exists(_path) or FileAccess.file_exists(_path + ".part"):
		return false
	_file = FileAccess.open(_path + ".part", FileAccess.WRITE_READ)
	_index.clear()
	if not _file:
		return false
	if not _file.store_buffer(_header(0)):
		_file.close()
		return false
	return true


func _write_frame(bytes: PackedByteArray) -> void:
	var end := _file.get_position()
	if end + bytes.size() + 32 + _index.size() * 4 >= _part_limit:
		if not _finish_part() or not _open_part():
			error = "Cannot save next video segment"
			return
		end = HEADER
	if frames % FPS == 0 and not Store.has_space(folder):
		error = "Video stopped: storage unavailable"
		return
	if (not _file.store_buffer("00dc".to_ascii_buffer()) or not _file.store_32(bytes.size())
			or not _file.store_buffer(bytes) or (bytes.size() % 2 and not _file.store_8(0))):
		error = "Cannot write video"
		return
	# AVIOLDINDEX entries are relative to 'movi', excluding each chunk's padding.
	_index.append_array(PackedInt32Array([0x63643030, 0x10, end - (HEADER - 4), bytes.size()]))
	frames += 1


func _header(data_end: int) -> PackedByteArray:
	# Single MJPEG video stream: fixed RIFF/hdrl/strl headers, movi, then idx1.
	var data := PackedByteArray()
	var count := _index.size() >> 2
	var buffer := SIZE.x * SIZE.y * 3
	data.append_array("RIFF".to_ascii_buffer())
	data.append_array(PackedInt32Array([data_end + _index.size() * 4]).to_byte_array())
	data.append_array("AVI LIST".to_ascii_buffer())
	data.append_array(PackedInt32Array([192]).to_byte_array())
	data.append_array("hdrlavih".to_ascii_buffer())
	data.append_array(PackedInt32Array([56, roundi(1000000.0 / FPS), buffer * FPS, 0,
			0x10, count, 0, 1, buffer, SIZE.x, SIZE.y, 0, 0, 0, 0]).to_byte_array())
	data.append_array("LIST".to_ascii_buffer())
	data.append_array(PackedInt32Array([116]).to_byte_array())
	data.append_array("strlstrh".to_ascii_buffer())
	data.append_array(PackedInt32Array([56]).to_byte_array())
	data.append_array("vidsMJPG".to_ascii_buffer())
	data.append_array(PackedInt32Array([0, 0, 0, 1, FPS, 0, count, buffer, -1, 0, 0,
			SIZE.x | (SIZE.y << 16)]).to_byte_array())
	data.append_array("strf".to_ascii_buffer())
	data.append_array(PackedInt32Array([40, 40, SIZE.x, SIZE.y, 1 | (24 << 16)]).to_byte_array())
	data.append_array("MJPG".to_ascii_buffer())
	data.append_array(PackedInt32Array([buffer, 0, 0, 0, 0]).to_byte_array())
	data.append_array("LIST".to_ascii_buffer())
	data.append_array(PackedInt32Array([maxi(4, data_end - HEADER + 4)]).to_byte_array())
	data.append_array("movi".to_ascii_buffer())
	return data


func _finish_part() -> bool:
	if not _file or not _file.is_open() or _index.is_empty():
		return false
	var data_end := _file.get_position()
	if (not _file.store_buffer("idx1".to_ascii_buffer()) or not _file.store_32(_index.size() * 4)
			or not _file.store_buffer(_index.to_byte_array())):
		return false
	_file.seek(0)
	return (_file.store_buffer(_header(data_end))
			and Store.publish(_file, _path, data_end + 8 + _index.size() * 4))


func _release_preview() -> void:
	active = false
	RenderingServer.frame_pre_draw.disconnect(_prepare)
	RenderingServer.frame_post_draw.disconnect(_capture)
	get_viewport().disable_3d = false
	if is_instance_valid(_preview):
		_preview.hide()
		_preview.queue_free()


func finish(end_ms := -1) -> bool:
	if not active:
		return false
	elapsed = (Time.get_ticks_msec() if end_ms < 0 else end_ms) - started
	_release_preview()
	while not _pending.is_empty():
		_drain()
	if not _previous.is_empty():
		_fill_until(ceili(elapsed * FPS / 1000.0), _previous)
	_view.queue_free()
	_slot = -1
	_previous = PackedByteArray()
	var ok := error.is_empty() and _finish_part()
	if _file and _file.is_open():
		_file.close()
	_index.clear()
	return ok and error.is_empty()


func _exit_tree() -> void:
	if not active:
		return
	# Unexpected teardown is not a successful stop. Leave the current part unlisted.
	_release_preview()
	for frame in _pending:
		WorkerThreadPool.wait_for_task_completion(frame.task)
	_file.close()
