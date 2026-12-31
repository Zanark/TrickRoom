extends Node3D

const Stream := preload("res://pose_stream.gd")
const Joggers := preload("res://joggers.gd")

@export_group("Joggers")
@export var jogger_cloth := false
@export_range(0.25, 1.75, 0.05) var cloth_strength := 1.0

@onready var actor = $Actor
@onready var cameras = $Cameras
@onready var hud := $HUD
@onready var deck = $HUD/Transport
var stream: Stream
var garment := Joggers.new()
var stepping := false
var _last_info := ""
var _last_shot := ""
var _close_request := OS.get_environment("TRICKROOM_STAGE_CLOSE")
var _next_check := 0


func _ready() -> void:
	hud.visible = true
	get_window().title = "TrickRoom Stage"
	var setting := OS.get_environment("TRICKROOM_STAGE")
	if setting.is_empty():
		_message("Use Open-Godot-Editor.cmd for live Play, or Start-Godot.cmd")
		return
	var config = JSON.parse_string(setting)
	if not config is Dictionary or not config.has_all(["file", "sha256", "definition", "rig", "port"]):
		_message("Invalid launch information")
		return
	var definition = JSON.parse_string(config.definition)
	if (not definition is Dictionary or config.definition.sha256_text() != config.rig
			or definition.coordinates != "unity-x-reflected-local-metres"
			or definition.schemaVersion != 1 or definition.nodes.size() not in range(17, 24)
			or definition.morphs.size() != 12 or config.port < 1 or config.port > 65535):
		_message("Incompatible character binding")
		return
	var error: String = actor.bind_character(config, definition)
	if not error.is_empty():
		_message(error)
		return
	garment.bind(actor)
	$HUD/Garment.visible = garment.mesh != null
	stream = Stream.new(int(config.port), config.rig, definition.nodes.size(), definition.morphs.size())
	deck.setup(self, config.rig, definition.nodes.size(), definition.morphs.size())
	_message("Waiting for Studio")


func _message(text: String) -> void:
	if text != _last_info:
		_last_info = text
		$HUD/Source/Status.text = text


func _notification(what: int) -> void:
	if what == NOTIFICATION_WM_CLOSE_REQUEST and stream:
		deck.stop_recording(Time.get_ticks_msec())


func _unhandled_key_input(event: InputEvent) -> void:
	if not event.pressed or event.echo or not stream:
		return
	if deck.shortcut(event):
		return
	match event.keycode:
		KEY_H:
			hud.visible = not hud.visible
			cameras.clean(not hud.visible)
		KEY_C:
			if not deck.reader and garment.mesh:
				jogger_cloth = not jogger_cloth
				garment.reset()
		KEY_J:
			if (not deck.reader and stream.fresh(Time.get_ticks_msec()) and stream.last.kind == 1
					and garment.eligible(stream.last.mask)):
				stepping = not stepping
				garment.reset()


func _physics_process(delta: float) -> void:
	if deck.reader:
		return
	if (jogger_cloth and stream and stream.fresh(Time.get_ticks_msec())
			and actor.visible and garment.eligible(stream.last.mask)):
		garment.simulate(delta, cloth_strength, stream.last.generation)
	else:
		garment.reset()


func _process(_delta: float) -> void:
	var now := Time.get_ticks_msec()
	# Paired game only. A take can be playing with its pose connection suspended.
	if not _close_request.is_empty() and now >= _next_check:
		_next_check = now + 250
		if FileAccess.file_exists(_close_request):
			deck.stop_recording(now)
			get_tree().quit()
			return
	if deck.reader:
		deck.advance(now)
	elif stream:
		var pose := stream.poll()
		now = Time.get_ticks_msec()
		var fresh := stream.fresh(now)
		if not fresh:
			stepping = false
			garment.reset()
			actor.clear()
			_message(stream.status if stream.last.is_empty() else "Input paused or stale")
		elif not pose.is_empty():
			actor.apply(pose)
			if not garment.eligible(pose.mask):
				stepping = false
				garment.reset()
			elif pose.kind != 1:
				stepping = false
			elif stepping:
				garment.step_demo(pose.stamp)
			var count := 0
			for i in actor.bones.size():
				count += (pose.mask >> i) & 1
			_message("%s   /   Rig %d of %d   /   Face %s" % [
				stream.status, count, actor.bones.size(), "on" if pose.face else "off"])
		deck.observe(now, pose, fresh)
	if stream:
		deck.refresh(now)
	if hud.visible:
		$HUD/Garment.visible = garment.mesh != null and not deck.reader
		if garment.mesh and not deck.reader:
			var ready: bool = actor.visible and garment.eligible(stream.last.mask)
			var label := "C   Cloth: " + ("Off" if not jogger_cloth else "On" if ready else "Waiting for legs")
			if ready and stream.last.kind == 1:
				label += "     J   Step test: " + ("On" if stepping else "Off")
			if $HUD/Garment/Status.text != label:
				$HUD/Garment/Status.text = label
		var shot := "%s   /   %d deg%s" % [
			"A" if cameras.selected == 0 else "B", cameras.current().fov,
			"   /   AUTO" if cameras.automatic else ""]
		if shot != _last_shot:
			_last_shot = shot
			$HUD/Shot/Lens.text = "CAM  " + shot
