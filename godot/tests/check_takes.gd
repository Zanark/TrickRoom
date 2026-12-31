extends "res://tests/check_stage.gd"

var deck
var shots: Array = []


func _finish_shot(label: String) -> void:
	var movie = deck.movie
	assert(not movie.active and movie.error == "" and movie.encoded > 0)
	assert(not root.disable_3d and root.get_camera_3d() == cameras.current())
	shots.append({"label": label, "folder": movie.folder, "parts": movie._part,
			"frames": movie.frames, "encoded": movie.encoded, "elapsed_ms": movie.elapsed})


func _click(control: Control) -> void:
	assert(control.is_visible_in_tree() and not control.disabled)
	var event := InputEventMouseButton.new()
	event.button_index = MOUSE_BUTTON_LEFT
	event.position = control.get_global_rect().get_center()
	event.pressed = true
	root.push_input(event, true)
	event.pressed = false
	root.push_input(event, true)


func _write(path: String, contents: PackedByteArray) -> void:
	var file := FileAccess.open(path, FileAccess.WRITE)
	assert(file and file.store_buffer(contents))
	file.close()


func _check_boundaries(live: String) -> void:
	var wrong = deck.Take.new("cd".repeat(32), actor.bones.size(), 12)
	assert(not wrong.open(deck.storage, live) and wrong.error.begins_with("Different rig"))
	wrong.close()
	var bytes := FileAccess.get_file_as_bytes(live)
	var normal: String = deck.storage
	deck.storage = out.path_join("invalid")
	assert(not deck.load_take(live))
	var folder: String = deck.Store.reserve(deck.storage, "Takes", "Damaged")
	var name := folder.path_join("Motion.trtake")
	_write(name + ".part", bytes)
	deck._populate()
	assert(deck.library.get_popup().is_item_disabled(0))
	assert(not deck.load_take(name + ".part"))
	_write(name, bytes.slice(0, 100))
	assert(not deck.load_take(name) and deck.reader.path == live)
	var corrupt := bytes.duplicate()
	corrupt.encode_u32(bytes.size() - 4, 0)
	_write(name, corrupt)
	assert(not deck.load_take(name) and deck.reader.path == live)
	corrupt = bytes.duplicate()
	corrupt.encode_float(deck.Take.HEADER + 8, NAN)
	_write(name, corrupt)
	assert(not deck.load_take(name) and deck.reader.path == live)
	corrupt = bytes.duplicate()
	corrupt.encode_float(deck.Take.HEADER + deck.reader._stride + 8, NAN)
	_write(name, corrupt)
	assert(deck.load_take(name))
	deck.seek(deck.reader.times[1])
	assert(not actor.visible and not deck.playing and not deck.reader.error.is_empty())
	_key(KEY_P)
	assert(not deck.playing and deck.reader and not actor.visible)
	deck.storage = normal
	assert(deck.load_take(live) and actor.visible)
	var occupied := FileAccess.get_sha256(name)
	var part := FileAccess.open(name + ".part", FileAccess.READ_WRITE)
	assert(not deck.Store.publish(part, name, bytes.size()))
	assert(FileAccess.get_sha256(name) == occupied)
	var blocked := out.path_join("blocked")
	_write(blocked, "not a folder".to_ascii_buffer())
	assert(deck.Store.reserve(blocked, "Takes", "Demo").is_empty())


func _run() -> void:
	out = OS.get_cmdline_user_args()[0]
	graphics = DisplayServer.get_name() != "headless"
	previews = graphics
	stage = load("res://stage.tscn").instantiate()
	root.add_child(stage)
	actor = stage.actor
	cameras = stage.cameras
	deck = stage.deck
	deck.storage = out.path_join("media")
	await _wait_for(func(): return actor.visible and stage.stream.accepted >= 5)
	assert(not DirAccess.dir_exists_absolute(deck.storage) and not deck.movie.active)
	assert(stage.stream.last.kind == 3 and not deck.reader and not deck.writer)
	var paste := InputEventKey.new()
	paste.keycode = KEY_V
	paste.ctrl_pressed = true
	paste.pressed = true
	root.push_input(paste)
	assert(not deck.movie.active)
	var head: int = actor.skeleton.find_bone("Head")
	var arm: int = actor.skeleton.find_bone("UpperArm.L")
	var initial: Quaternion = actor.skeleton.get_bone_pose_rotation(arm)
	_key(KEY_T)
	assert(deck.writer and deck.writer.kind == 3)
	if graphics:
		_key(KEY_V)
		assert(deck.movie.active and deck.writer)
		await _image("live-controls")
		assert(root.disable_3d)
		_key(KEY_H)
		var shot := await _image("on-air")
		var view: Image = deck.movie._view.get_texture().get_image()
		assert(_pixels(shot, view) < 100)
		_key(KEY_H)
	await create_timer(0.65).timeout
	_key(KEY_2)
	_drag(MOUSE_BUTTON_RIGHT, Vector2(46, 0))
	var position: Vector3 = cameras.current().position
	_key(KEY_W)
	await create_timer(0.13).timeout
	_key(KEY_W, false)
	assert(cameras.selected == 1 and cameras.current().position.distance_to(position) > 0.01)
	_signal_phase("lost")
	await _wait_for(func(): return not actor.visible and not stage.stream.last.is_empty())
	var gap: int = Time.get_ticks_msec() - deck._record_start
	await create_timer(0.23).timeout
	_signal_phase("found")
	await _wait_for(func(): return actor.visible)
	await create_timer(0.55).timeout
	_key(KEY_T)
	assert(not deck.writer and not deck.reader and FileAccess.file_exists(deck.latest))
	var live: String = deck.latest
	var original := FileAccess.get_sha256(live)
	if graphics:
		assert(deck.movie.active)
		_key(KEY_V)
		_finish_shot("live")
	_key(KEY_HOME)
	assert(deck.reader and not deck.playing and deck.cursor == 0)
	assert(initial.angle_to(actor.skeleton.get_bone_pose_rotation(arm)) < 0.002)
	deck.timeline.value = gap + 60
	assert(not actor.visible)
	deck.seek(deck.reader.duration - 100)
	assert(actor.visible)
	_key(KEY_B)
	await _wait_for(func(): return actor.visible and not deck.reader)
	_click(deck.row.NextFile)
	assert(deck.armed and not deck.writer)
	_signal_phase("video-source")
	await _wait_for(func(): return deck.writer and deck.writer.kind == 2)
	if graphics:
		_click(deck.row.Video)
		assert(deck.movie.active)
	await create_timer(0.26).timeout
	_key(KEY_1)
	await create_timer(0.3).timeout
	_signal_phase("video-end")
	await _wait_for(func(): return not deck.writer and deck.latest != live)
	if graphics:
		_finish_shot("file")
	var video: String = deck.latest
	assert(FileAccess.file_exists(video))
	_signal_phase("demo")
	await _wait_for(func(): return actor.visible and stage.stream.last.kind == 1)
	if stage.garment.mesh:
		_key(KEY_J)
		_key(KEY_C)
		await _wait_for(func(): return stage.garment.offsets().size() == 2)
	_click(deck.row.Motion)
	assert(deck.writer and not deck.movie.active)
	await create_timer(0.6).timeout
	stage._notification(Node.NOTIFICATION_WM_CLOSE_REQUEST)
	assert(not deck.writer and deck.latest != video)
	var demo: String = deck.latest
	if graphics:
		_key(KEY_V)
		assert(deck.movie.active and not deck.writer)
		_key(KEY_P)
		assert(not deck.reader)
		await create_timer(0.28).timeout
		_key(KEY_2)
		await create_timer(0.32).timeout
	_signal_phase("disconnect")
	await _wait_for(func(): return not actor.visible)
	if graphics:
		await _wait_for(func(): return not deck.movie.active)
		assert(deck.latest == demo)
		_finish_shot("demo")
	_key(KEY_P)
	assert(deck.playing and actor.visible and deck.reader.kind == 1)
	_key(KEY_L)
	deck.seek(deck.reader.duration - 20)
	await create_timer(0.12).timeout
	assert(deck.playing and deck.cursor < deck.reader.duration)
	_key(KEY_L)
	_key(KEY_P)
	assert(not deck.playing)
	if stage.garment.mesh:
		var saved: PackedVector3Array = deck.reader.at(deck.cursor).cloth
		assert(saved.size() == 2 and saved == stage.garment.offsets() and not stage.stepping)
	_key(KEY_O)
	await process_frame
	var menu: PopupMenu = deck.library.get_popup()
	assert(menu.item_count == 3)
	for i in menu.item_count:
		if menu.get_item_metadata(i) == live:
			menu.index_pressed.emit(i)
			break
	menu.hide()
	assert(deck.reader.path == live and deck.cursor == 0 and not deck.playing)
	_check_boundaries(live)
	var first: Transform3D = actor.skeleton.get_bone_global_pose(head)
	var channel = actor.shapes[0]
	var value: float = channel.mesh.get_blend_shape_value(channel.shape)
	_key(KEY_R)
	_key(KEY_1)
	_drag(MOUSE_BUTTON_LEFT, Vector2(1000, 0))
	await create_timer(0.2).timeout
	assert(deck.cursor == 0 and actor.skeleton.get_bone_global_pose(head).is_equal_approx(first))
	assert(channel.mesh.get_blend_shape_value(channel.shape) == value)
	if graphics:
		await _image("take-controls")
		_key(KEY_V)
		assert(deck.movie.active and deck.playing)
		await create_timer(0.4).timeout
		_key(KEY_2)
		_key(KEY_SPACE)
		assert(cameras.automatic and deck.movie.active)
		await _wait_for(func(): return not deck.movie.active)
		_finish_shot("rear")
		_key(KEY_1)
		_key(KEY_R)
		_key(KEY_HOME)
		assert(actor.skeleton.get_bone_global_pose(head).is_equal_approx(first))
		_key(KEY_H)
		var clean := await _image("")
		clean.save_png(out.path_join("clean.png"))
		_key(KEY_H)
		await _image("overlay")
		# Exercise real rollover and all indices without generating two gigabytes.
		deck.movie._part_limit = 600000
		_click(deck.row.Video)
		assert(deck.playing and deck.movie.active and not deck.writer)
		await create_timer(0.5).timeout
		_drag(MOUSE_BUTTON_LEFT, Vector2(360, 70))
		await _wait_for(func(): return not deck.movie.active)
		_finish_shot("wide")
		assert(deck.movie._part > 1)
	assert(FileAccess.get_sha256(live) == original)
	report = {"graphics": graphics, "shots": shots, "duration": deck.reader.duration,
			"samples": deck.reader.times.size(), "camera_independent": true, "gap": true,
			"cloth": stage.garment.mesh != null, "malformed_rejected": true}
	_key(KEY_B)
	assert(not actor.visible)
	stage.free()
	stage = load("res://stage.tscn").instantiate()
	root.add_child(stage)
	deck = stage.deck
	deck.storage = out.path_join("media")
	assert(deck.latest.is_empty() and deck.load_take(live))
	assert(stage.actor.visible and not deck.playing and not deck.movie.active)
	_key(KEY_P)
	await _wait_for(func(): return deck.cursor > 0)
	assert(not stage.stream.accepted and deck.playing)
	report.fresh_stage_replay = true
	if graphics:
		deck.storage = out.path_join("interrupted")
		_key(KEY_V)
		await RenderingServer.frame_post_draw
		var target: String = deck.movie.folder.path_join("Shot-001.avi")
		assert(deck.movie.active)
		stage.free()
		assert(not root.disable_3d and not FileAccess.file_exists(target))
		assert(FileAccess.file_exists(target + ".part"))
		report.unfinished_unlisted = true
	var file := FileAccess.open(out.path_join("report.json"), FileAccess.WRITE)
	file.store_string(JSON.stringify(report, "  "))
	file.close()
	quit(0)
