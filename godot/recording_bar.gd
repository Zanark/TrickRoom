extends PanelContainer
## The input, the performance on disk and the active camera are independent clocks.

const Take := preload("res://motion_take.gd")
const Movie := preload("res://stage_movie.gd")
const Store := preload("res://recording_store.gd")
const INPUT_TIMEOUT_MS := 2000

var row := {}
@onready var timeline: HSlider = $Rows/Timeline
@onready var library: MenuButton = $Rows/Controls/Library
var storage := ProjectSettings.globalize_path("res://").path_join("../.local/godot-recordings").simplify_path()
var writer: Take
var reader: Take
var movie := Movie.new()
var latest := ""
var playing := false
var looping := false
var cursor := 0
var armed := false
var _stage
var _rig: String
var _joints: int
var _shapes: int
var _record_start := 0
var _play_start := 0
var _session := PackedByteArray()
var _armed_session := PackedByteArray()
var _generation := 0
var _last_input := 0
var _gap := false
var _resume_drag := false
var _notice := ""
var _notice_until := 0
var _last_status := ""
var _presented: Dictionary = {}
var _failed := false


func _ready() -> void:
	add_child(movie)


func _button_style(color: Color) -> StyleBoxFlat:
	var style := StyleBoxFlat.new()
	style.bg_color = color
	style.set_corner_radius_all(7)
	style.set_content_margin_all(5.0)
	style.content_margin_left = 10.0
	style.content_margin_right = 10.0
	return style


func setup(stage, rig: String, joints: int, shapes: int) -> void:
	_stage = stage
	_rig = rig
	_joints = joints
	_shapes = shapes
	var normal := _button_style(Color("123738"))
	var hover := _button_style(Color("1b5151"))
	var pressed := _button_style(Color("24645d"))
	var disabled := _button_style(Color("112426"))
	for button in $Rows/Controls.get_children():
		row[button.name] = button
		if button is Button:
			button.focus_mode = Control.FOCUS_NONE
			button.add_theme_stylebox_override("normal", normal)
			button.add_theme_stylebox_override("hover", hover)
			button.add_theme_stylebox_override("pressed", pressed)
			button.add_theme_stylebox_override("disabled", disabled)
			button.add_theme_color_override("font_color", Color("d1faf0"))
			button.add_theme_font_size_override("font_size", 15)
	row.Motion.pressed.connect(toggle_motion)
	row.NextFile.pressed.connect(arm_file)
	row.Video.pressed.connect(toggle_video)
	row.Play.pressed.connect(toggle_play)
	row.Start.pressed.connect(rewind)
	row.Loop.pressed.connect(toggle_loop)
	row.Source.pressed.connect(back_to_input)
	row.Folder.pressed.connect(open_folder)
	library.about_to_popup.connect(_populate)
	library.get_popup().index_pressed.connect(_select)
	timeline.drag_started.connect(_begin_drag)
	timeline.value_changed.connect(func(value): seek(int(value)))
	timeline.drag_ended.connect(_end_drag)
	visible = true
	refresh(Time.get_ticks_msec())


func _note(text: String, failed := false) -> void:
	_notice = text
	_failed = failed
	_notice_until = 0 if text.is_empty() else Time.get_ticks_msec() + 5000


func _title() -> void:
	var title := "TrickRoom Stage"
	if writer:
		title += "  |  REC MOTION"
	if movie.active:
		title += "  |  REC VIDEO"
	if armed:
		title += "  |  ARMED FOR VIDEO FILE"
	get_window().title = title


func shortcut(event: InputEventKey) -> bool:
	if event.ctrl_pressed or event.alt_pressed or event.meta_pressed:
		return false
	match event.keycode:
		KEY_T:
			if event.shift_pressed:
				arm_file()
			else:
				toggle_motion()
		KEY_V: toggle_video()
		KEY_O:
			if not library.disabled:
				_stage.cameras.release_controls()
				library.show_popup()
		KEY_P: toggle_play()
		KEY_HOME: rewind()
		KEY_L: toggle_loop()
		KEY_B: back_to_input()
		KEY_LEFT, KEY_RIGHT:
			if reader:
				seek(cursor + (1000 if event.keycode == KEY_RIGHT else -1000))
		_: return false
	return true


func arm_file() -> void:
	if reader or writer:
		return
	armed = not armed
	_armed_session = _stage.stream.last.get("session", PackedByteArray())
	_title()
	_note("Waiting for Test from video..." if armed else "File capture cancelled")


func toggle_motion() -> void:
	if armed:
		arm_file()
	elif writer:
		_finish_motion(Time.get_ticks_msec())
	elif reader:
		_note("B: return to input to record a performance")
	else:
		var now := Time.get_ticks_msec()
		if not _stage.stream.fresh(now) or not _stage.actor.visible:
			_note("Wait for a visible character")
			return
		_begin_motion(now, _stage.stream.last)


func _begin_motion(now: int, pose: Dictionary) -> void:
	armed = false
	writer = Take.new(_rig, _joints, _shapes)
	if not writer.begin(storage, pose.kind):
		_abort_motion()
		return
	_bind_input(now, pose)
	_record_start = now
	_gap = false
	_note("")
	_title()
	_sample(now, pose)


func _bind_input(now: int, pose: Dictionary) -> void:
	_session = pose.session
	_generation = pose.generation
	_last_input = now


func _sample(now: int, pose: Dictionary) -> void:
	var life := 0
	if not pose.is_empty():
		life = floori(Take.STALE_MS - (now - pose.started) - pose.age_ms)
	var gap: bool = life <= 0 or not _stage.actor.visible
	if gap and _gap:
		return
	_gap = gap
	if not writer.append(now - _record_start, life, pose, _stage.actor, _stage.garment):
		_abort_motion()


func _abort_motion() -> void:
	writer.close()
	writer = null
	_title()
	_note("Motion not saved. Check storage.", true)


func _finish_motion(now: int) -> void:
	if writer.finish(now - _record_start):
		latest = writer.path
		_note("Motion saved. P: replay")
	else:
		_note(writer.error if not writer.error.is_empty() else "Motion not saved. Check storage.", true)
	writer = null
	_title()


func observe(now: int, pose: Dictionary, fresh: bool) -> void:
	if writer or movie.active:
		if fresh:
			_last_input = now
		# A file pause/EOF, a seek or a new input must not splice another take into this one.
		var boundary: bool = not pose.is_empty() and (pose.session != _session
				or pose.generation != _generation or (pose.kind == 2 and not fresh))
		if boundary or now - _last_input >= INPUT_TIMEOUT_MS:
			stop_recording(now)
	if (armed and fresh and not pose.is_empty() and pose.kind == 2
			and pose.session != _armed_session):
		_begin_motion(now, pose)
		return
	if not writer:
		return
	if now - _record_start >= Take.MAX_MS or writer.times.size() >= Take.MAX_SAMPLES:
		_finish_motion(now)
	elif not fresh:
		_sample(now, {})
	elif not pose.is_empty():
		_sample(now, pose)


func stop_recording(now: int) -> void:
	if writer:
		_finish_motion(now)
		if movie.active:
			var motion_ok := not _failed
			_finish_video()
			if not _failed:
				_note("Both saved. P: replay" if motion_ok else "Only video saved", not motion_ok)
	elif movie.active:
		_finish_video()


func _populate() -> void:
	var popup := library.get_popup()
	popup.clear()
	var base := storage.path_join("Takes")
	var directory := Store.directory(storage, "Takes")
	if directory:
		var names := directory.get_directories()
		names.sort()
		names.reverse()
		for name in names:
			var file := base.path_join(name).path_join("Motion.trtake")
			if Store.is_take(storage, file):
				popup.add_item(name)
				popup.set_item_metadata(popup.item_count - 1, file)
	if popup.item_count == 0:
		popup.add_item("No takes yet. T records motion.")
		popup.set_item_disabled(0, true)


func _select(index: int) -> void:
	load_take(library.get_popup().get_item_metadata(index))


func load_take(path: String) -> bool:
	if writer or movie.active or armed:
		return false
	var next := Take.new(_rig, _joints, _shapes)
	if not next.open(storage, path) or next.at(0).is_empty():
		_note(next.error, true)
		next.close()
		return false
	if reader:
		reader.close()
	reader = next
	latest = path
	playing = false
	looping = false
	_resume_drag = false
	_presented = {}
	_stage.stepping = false
	_stage.garment.reset()
	_stage.stream.suspend()
	timeline.set_value_no_signal(0)
	timeline.max_value = reader.duration
	seek(0)
	_note("Take cued. P: play  /  V: film")
	return true


func back_to_input() -> void:
	if not reader or movie.active:
		return
	reader.close()
	reader = null
	playing = false
	_resume_drag = false
	_presented = {}
	_stage.garment.reset()
	_stage.actor.clear()
	_note("Waiting for Studio input")


func toggle_play() -> void:
	if writer or armed or (movie.active and not reader):
		return
	if not reader:
		if latest.is_empty():
			_note("O: open a saved take")
			return
		if not load_take(latest):
			return
	if not reader.error.is_empty():
		return
	if not playing and cursor >= reader.duration:
		seek(0)
	_note("")
	playing = not playing
	_play_start = Time.get_ticks_msec() - cursor


func toggle_loop() -> void:
	if reader:
		looping = not looping


func rewind() -> void:
	if writer or movie.active or armed:
		return
	if not reader and (latest.is_empty() or not load_take(latest)):
		return
	playing = false
	seek(0)


func _begin_drag() -> void:
	_resume_drag = playing
	playing = false


func _end_drag(_changed: bool) -> void:
	if _resume_drag and reader and reader.error.is_empty():
		playing = true
		_play_start = Time.get_ticks_msec() - cursor
	_resume_drag = false


func seek(ms: int) -> void:
	if not reader or not reader.error.is_empty():
		return
	_note("")
	cursor = clampi(ms, 0, reader.duration)
	_play_start = Time.get_ticks_msec() - cursor
	_present()


func advance(now: int) -> void:
	if not playing:
		return
	cursor = maxi(0, now - _play_start)
	if cursor >= reader.duration:
		if looping:
			cursor %= reader.duration
			_play_start = now - cursor
		else:
			cursor = reader.duration
			playing = false
			if movie.active:
				_finish_video(_play_start + reader.duration)
	_present()


func _present() -> void:
	var pose := reader.at(cursor)
	if pose.is_empty():
		if movie.active:
			_finish_video()
		# Never put an unrelated live source on screen after a damaged sample.
		playing = false
		_stage.garment.reset()
		_stage.actor.clear()
		_presented = {}
		return
	timeline.set_value_no_signal(cursor)
	if is_same(_presented, pose):
		return
	_presented = pose
	_stage.actor.apply(pose)
	if pose.mask:
		_stage.garment.replay(pose.mask, pose.cloth)
	else:
		_stage.garment.reset()


func toggle_video() -> void:
	if movie.active:
		_finish_video()
		return
	if reader and not reader.error.is_empty():
		return
	if not reader and (not _stage.stream.fresh(Time.get_ticks_msec()) or not _stage.actor.visible):
		_note("Wait for active input or open a take")
		return
	var label: String = "Take" if reader else Store.KINDS[_stage.stream.last.kind]
	if not movie.begin(storage, label, _stage.cameras):
		_note("Cannot start video. Check storage and graphics.", true)
		return
	_note("")
	if reader:
		if not playing:
			toggle_play()
			_play_start = movie.started - cursor
	else:
		_bind_input(movie.started, _stage.stream.last)
	_title()


func _finish_video(end_ms := -1) -> void:
	var saved := movie.finish(end_ms)
	_title()
	_note("Video saved. Open Folder" if saved else (
			movie.error if not movie.error.is_empty() else "Video not saved. Check storage."), not saved)


func open_folder() -> void:
	if not DirAccess.dir_exists_absolute(storage):
		_note("No recordings yet")
	elif OS.shell_open(storage) != OK:
		_note("Open .local / godot-recordings")


func _clock(ms: int) -> String:
	return "%02d:%02d" % [floori(ms / 60000.0), floori(ms / 1000.0) % 60]


func refresh(now: int) -> void:
	if movie.active and not movie.error.is_empty():
		_finish_video()
	if reader:
		_stage._message("TAKE   /   %s   /   %s  of  %s" % [
			"Playing" if playing else "Paused", _timecode(cursor), _timecode(reader.duration)])
	var invalid: bool = reader != null and not reader.error.is_empty()
	var status := _notice if now < _notice_until else ""
	if writer:
		status = "REC motion " + _clock(now - _record_start)
	elif armed:
		status = "Armed: next file"
	if movie.active:
		status = (status if writer or armed else "") + "   REC video " + _clock(now - movie.started)
	if _failed and now < _notice_until:
		status = _notice
	if invalid:
		status = reader.error + ". Open another take."
	if status.is_empty():
		status = Store.KINDS[reader.kind] + " take" if reader else (
				"P: replay last take" if not latest.is_empty() else "No recording")
	var state := str([status, playing, looping, reader != null, writer != null, armed,
			movie.active, not latest.is_empty(), invalid, _failed and now < _notice_until])
	if state == _last_status:
		return
	_last_status = state
	row.Status.text = status
	row.Motion.text = "T  Stop motion" if writer else "T  Record motion"
	row.Motion.modulate = Color("ffad91") if writer else Color.WHITE
	row.Motion.visible = not reader
	row.Motion.disabled = reader != null or armed
	row.NextFile.text = "Cancel arm" if armed else "Arm next file"
	row.NextFile.visible = not reader and not writer
	row.Video.text = "V  Stop video" if movie.active else "V  Record video"
	row.Video.modulate = Color("ffad91") if movie.active else Color.WHITE
	row.Video.disabled = invalid
	row.Play.text = "P  Pause" if playing else "P  Play"
	row.Play.disabled = invalid or writer != null or armed or (not reader and (movie.active or latest.is_empty()))
	row.Start.visible = reader != null
	row.Start.disabled = invalid or movie.active
	row.Loop.visible = reader != null
	row.Loop.disabled = invalid
	row.Loop.text = "L  Loop on" if looping else "L  Loop"
	row.Source.visible = reader != null
	row.Source.disabled = movie.active
	library.disabled = writer != null or armed or movie.active
	timeline.visible = reader != null and not invalid
	var highlight: bool = invalid or writer != null or movie.active or armed or (_failed and now < _notice_until)
	row.Status.modulate = Color("ffac94") if highlight else Color("adf5db")


func _timecode(ms: int) -> String:
	return "%s.%d" % [_clock(ms), floori(ms / 100.0) % 10]


func _exit_tree() -> void:
	if writer:
		writer.close()
	if reader:
		reader.close()
