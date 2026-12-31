extends SceneTree
## Test-only entry point. All pixel readbacks are of the synthetic stage, never the desktop.

var stage
var actor
var cameras
var out: String
var graphics := false
var previews := false
var report := {}


func _initialize() -> void:
	_run.call_deferred()


func _signal_phase(name: String) -> void:
	var marker := FileAccess.open(out.path_join(name), FileAccess.WRITE)
	marker.close()


func _key(code: Key, down := true) -> void:
	var event := InputEventKey.new()
	event.keycode = code
	event.pressed = down
	root.push_input(event)


func _drag(button: MouseButton, movement: Vector2) -> void:
	var press := InputEventMouseButton.new()
	press.button_index = button
	press.pressed = true
	root.push_input(press)
	var motion := InputEventMouseMotion.new()
	motion.screen_relative = movement
	root.push_input(motion)
	press.pressed = false
	root.push_input(press)


func _image(label: String) -> Image:
	await RenderingServer.frame_post_draw
	var image := root.get_texture().get_image()
	if previews and not label.is_empty():
		assert(image.save_png(out.path_join(label + ".png")) == OK)
	return image


func _pixels(a: Image, b: Image, start_y := 0.0) -> int:
	var changed := 0
	for y in range(int(a.get_height() * start_y), a.get_height(), 3):
		for x in range(0, a.get_width(), 3):
			if a.get_pixel(x, y) != b.get_pixel(x, y):
				changed += 1
	return changed


func _wait_for(match_frame: Callable) -> void:
	var until := Time.get_ticks_msec() + 30000
	while Time.get_ticks_msec() < until:
		await process_frame
		if match_frame.call():
			return
	push_error("Stage did not reach the requested state: " + stage._last_info)
	quit(1)


func _check_wire() -> void:
	var stream = preload("res://pose_stream.gd").new(1, "ab".repeat(32), 1, 1)
	var data := "TRP1".to_ascii_buffer()
	data.resize(125)
	data.encode_u16(4, 1)
	data.encode_u16(6, 1)
	data[8] = 1
	for i in range(24, 56):
		data[i] = 0xab
	data.encode_u64(60, 7)
	data.encode_u64(68, 42)
	data.encode_float(92, 0.25)
	data.encode_u16(100, 1)
	data.encode_u16(102, 1)
	data.encode_float(116, 1)
	data[120] = 1
	assert(stream.decode(data, 43, 100).is_empty())
	assert(stream.decode(data.slice(0, 124), 42, 100).is_empty())
	for offset in [8, 24, 116, 120, 121]:
		var bad := data.duplicate()
		if offset == 116 or offset == 121:
			bad.encode_float(offset, NAN if offset == 116 else 0.5)
		else:
			bad[offset] = 2 if offset == 120 else 0
		assert(stream.decode(bad, 42, 100).is_empty())
	stream.last = stream.decode(data, 42, 100)
	assert(stream.fresh(450) and not stream.fresh(451))
	assert(stream.decode(data, 42, 100).is_empty())


func _run() -> void:
	_check_wire()
	var args := OS.get_cmdline_user_args()
	out = args[0]
	previews = args.has("previews")
	graphics = DisplayServer.get_name() != "headless"
	stage = load("res://stage.tscn").instantiate()
	root.add_child(stage)
	actor = stage.actor
	cameras = stage.cameras
	if not stage.stream:
		push_error(stage._last_info)
		quit(1)
		return
	var all_roles: int = (1 << actor.bones.size()) - 1
	await _wait_for(func(): return actor.visible and stage.stream.accepted >= 3)
	assert(stage.stream.last.kind == 1 and stage.stream.last.mask == all_roles)
	var head: int = actor.skeleton.find_bone("Head")
	var arm: int = actor.skeleton.find_bone("UpperArm.L")
	var start_head: Quaternion = actor.skeleton.get_bone_pose_rotation(head)
	var start_arm: Quaternion = actor.skeleton.get_bone_pose_rotation(arm)
	_signal_phase("move")
	await _wait_for(func(): return actor.visible and start_head.angle_to(
			actor.skeleton.get_bone_pose_rotation(head)) > 0.1)
	assert(start_arm.angle_to(actor.skeleton.get_bone_pose_rotation(arm)) > 0.1)
	var jaw := false
	for binding in actor.shapes:
		var value: float = binding.mesh.get_blend_shape_value(binding.shape)
		assert(is_equal_approx(value, stage.stream.last.weights[binding.channel]))
		if binding.mesh.mesh.get_blend_shape_name(binding.shape) == &"TR_Jaw_Open":
			jaw = value > 0.15
	assert(jaw)
	report.joints = actor.skeleton.get_bone_count()
	report.driven = actor.bones.size()
	report.bindings = actor.shapes.size()
	report.meshes = actor.find_children("*", "MeshInstance3D", true, false).size()
	# Freeze a synthetic sample only in this test to separate lens movement from acting.
	stage.set_process(false)
	var direction: Transform3D = actor.skeleton.get_bone_global_pose(head)
	var wide: Transform3D = cameras.current().transform
	if graphics:
		await _image("controls")
	_key(KEY_H)
	assert(not stage.hud.visible)
	var empty: Image
	if graphics:
		var full := await _image("wide")
		actor.visible = false
		empty = await _image("empty")
		actor.visible = true
		report.full_samples = _pixels(full, empty)
		report.lower_samples = _pixels(full, empty, 0.78)
		assert(report.full_samples > 200 and report.lower_samples > 10)
	_key(KEY_2)
	assert(cameras.selected == 1 and root.get_camera_3d() == cameras.current())
	var portrait: Transform3D = cameras.current().transform
	if graphics:
		var expressive := await _image("portrait")
		for item in actor.shapes:
			item.mesh.set_blend_shape_value(item.shape, 0.0)
		var neutral := await _image("")
		report.expression_samples = _pixels(expressive, neutral)
		assert(report.expression_samples > 0)
		actor.apply(stage.stream.last)
	_drag(MOUSE_BUTTON_LEFT, Vector2(1047, 0))
	assert(cameras.current().position.z < 0)
	var mark: int = stage.stream.accepted
	stage.set_process(true)
	await _wait_for(func(): return actor.visible and stage.stream.accepted >= mark + 3)
	assert(actor.skeleton.get_bone_global_pose(head).is_equal_approx(direction))
	stage.set_process(false)
	if graphics:
		await _image("rear")
	_drag(MOUSE_BUTTON_RIGHT, Vector2(140, -30))
	var look: Transform3D = cameras.current().transform
	_key(KEY_W)
	_key(KEY_E)
	await process_frame
	await process_frame
	_key(KEY_W, false)
	_key(KEY_E, false)
	assert(cameras.current().position.distance_to(look.origin) > 0.0001)
	var lens: float = cameras.current().fov
	_drag(MOUSE_BUTTON_WHEEL_UP, Vector2.ZERO)
	assert(cameras.current().fov < lens)
	var changed: Transform3D = cameras.current().transform
	_key(KEY_1)
	assert(cameras.current().transform.is_equal_approx(wide))
	_key(KEY_2)
	assert(cameras.current().transform.is_equal_approx(changed))
	_key(KEY_R)
	assert(cameras.current().transform.is_equal_approx(portrait))
	_key(KEY_SPACE)
	await process_frame
	await process_frame
	assert(not cameras.current().transform.is_equal_approx(portrait))
	_key(KEY_ESCAPE)
	assert(not cameras.automatic and Input.mouse_mode != Input.MOUSE_MODE_CAPTURED)
	assert(actor.skeleton.get_bone_global_pose(head).is_equal_approx(direction))
	_key(KEY_1)
	report.camera_independent = true
	stage.set_process(true)
	mark = stage.stream.accepted
	await _wait_for(func(): return actor.visible and stage.stream.accepted >= mark + 3)
	assert(not stage.jogger_cloth and not stage.stepping)
	var garment = stage.garment
	var original: Skin
	if garment.mesh:
		original = garment.mesh.skin
		_key(KEY_J)
		_key(KEY_C)
		assert(stage.jogger_cloth and stage.stepping)
		await _wait_for(func(): return (garment.mesh.skin != original
				and garment._legs[0].displacement.length() > 0.003))
		var leg = garment._legs[0]
		var upper: Transform3D = (garment.mesh.skin.get_bind_pose(leg.upper_slot)
				* original.get_bind_pose(leg.upper_slot).affine_inverse())
		var lower: Transform3D = (garment.mesh.skin.get_bind_pose(leg.lower_slot)
				* original.get_bind_pose(leg.lower_slot).affine_inverse())
		var ankle: Vector3 = actor.skeleton.get_bone_rest(leg.foot).origin
		assert(upper.origin.length() < 0.0001 and (lower * ankle).distance_to(ankle) < 0.0001)
		assert(lower.origin.length() > 0.002 and lower.origin.length() <= 0.0251)
		_key(KEY_C)
		assert(garment.mesh.skin == original and not stage.jogger_cloth)
		_key(KEY_C)
		report.joggers = true
	else:
		_key(KEY_C)
		_key(KEY_J)
		assert(not stage.jogger_cloth and not stage.stepping)
		report.joggers = false
	_signal_phase("face")
	var head_only: int = 1 << actor.bones.find(head)
	await _wait_for(func(): return (actor.visible and (stage.stream.last.mask & head_only) != 0
			and (stage.stream.last.mask & 1) == 0 and stage.stream.last.face))
	assert(not stage.stepping)
	if garment.mesh:
		assert(garment.mesh.skin == original and garment._legs[0].displacement == Vector3.ZERO)
		_key(KEY_C)
	if graphics:
		# Recheck at draw time: the first shader draw or a delayed pull can expire the link.
		var first := await _image("")
		report.first_partial_samples = _pixels(first, empty)
		mark = stage.stream.accepted
		await _wait_for(func(): return (actor.visible and stage.stream.accepted >= mark + 3
				and (stage.stream.last.mask & 1) == 0 and stage.stream.last.face))
		var upper := await _image("face")
		assert(actor.visible and stage.stream.last.mask & head_only)
		report.face_samples = _pixels(upper, empty)
		report.leaked_lower_samples = _pixels(upper, empty, 0.70)
		if report.face_samples <= 10 or report.leaked_lower_samples != 0:
			push_error("Incorrect partial rendering: " + str(report))
			quit(1)
			return
	_signal_phase("no-face")
	await _wait_for(func(): return actor.visible and not stage.stream.last.face)
	for binding in actor.shapes:
		assert(binding.mesh.get_blend_shape_value(binding.shape) == 0.0)
	_signal_phase("stale")
	await _wait_for(func(): return not actor.visible and not stage.stream.last.is_empty())
	report.stale_cleared = true
	_signal_phase("resume")
	await _wait_for(func(): return actor.visible and stage.stream.last.face)
	if args.has("inference"):
		if args.has("record-replay"):
			stage.deck.storage = out.path_join("media")
			stage.deck.arm_file()
			assert(stage.deck.armed and not stage.deck.writer)
		_signal_phase("replay")
		await _wait_for(func(): return (actor.visible and stage.stream.last.kind == 2
				and stage.stream.last.face))
		_key(KEY_J)
		assert(not stage.stepping)
		report.fixture_replay = true
		if args.has("record-replay"):
			await _check_file_take()
	_signal_phase("stop")
	await _wait_for(func(): return not actor.visible and stage.stream.last.is_empty())
	report.disconnect_cleared = true
	report.accepted = stage.stream.accepted
	report.graphics = graphics
	var result := FileAccess.open(out.path_join("stage.json"), FileAccess.WRITE)
	result.store_string(JSON.stringify(report, "  "))
	result.close()
	quit(0)


func _check_file_take() -> void:
	var deck = stage.deck
	assert(deck.writer and deck.writer.kind == 2 and not deck.armed)
	_key(KEY_V)
	assert(deck.movie.active)
	await create_timer(0.4).timeout
	_key(KEY_2)
	_key(KEY_SPACE)
	await _wait_for(func(): return not deck.writer and not deck.movie.active)
	assert(FileAccess.file_exists(deck.latest) and deck.movie.error.is_empty())
	var movie = deck.movie
	report.shot = {"folder": movie.folder, "frames": movie.frames, "parts": movie._part,
			"elapsed_ms": movie.elapsed, "encoded": movie.encoded}
	_key(KEY_HOME)
	assert(deck.reader and deck.reader.kind == 2)
	report.take_samples = deck.reader.times.size()
	_key(KEY_P)
	await _wait_for(func(): return actor.visible and deck.playing and deck.reader.at(deck.cursor).face)
	assert(stage.stream.last.is_empty())
	_key(KEY_B)
	assert(not deck.reader and not actor.visible)
