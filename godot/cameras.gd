extends Node3D

@onready var shots: Array[Camera3D] = [$Wide, $Portrait]
var selected := 0
var automatic := false
var _home: Array[Transform3D] = []
var _lenses: Array[float] = []
var _drag := MOUSE_BUTTON_NONE
var _held := {}
var _clean := false


func _ready() -> void:
	selected = 1 if $Portrait.current else 0
	for shot in shots:
		_home.append(shot.transform)
		_lenses.append(shot.fov)
	get_window().focus_exited.connect(release_controls)


func current() -> Camera3D:
	return shots[selected]


func cut(index: int) -> void:
	release_controls()
	automatic = false
	selected = index
	current().make_current()


func reset() -> void:
	cut(selected)
	current().transform = _home[selected]
	current().fov = _lenses[selected]


func release_controls() -> void:
	_held.clear()
	_drag = MOUSE_BUTTON_NONE
	Input.mouse_mode = Input.MOUSE_MODE_HIDDEN if _clean else Input.MOUSE_MODE_VISIBLE


func clean(enabled: bool) -> void:
	_clean = enabled
	release_controls()


func _unhandled_input(event: InputEvent) -> void:
	if event is InputEventKey and not event.echo:
		var key: int = event.keycode
		if not event.pressed:
			_held.erase(key)
			return
		match key:
			KEY_1: cut(0)
			KEY_2: cut(1)
			KEY_R: reset()
			KEY_ESCAPE:
				automatic = false
				release_controls()
			KEY_SPACE:
				release_controls()
				automatic = not automatic
			KEY_W, KEY_A, KEY_S, KEY_D, KEY_Q, KEY_E, KEY_SHIFT:
				_held[key] = true
				automatic = false
	elif event is InputEventMouseButton:
		var button: int = event.button_index
		if button in [MOUSE_BUTTON_LEFT, MOUSE_BUTTON_RIGHT]:
			if event.pressed:
				automatic = false
				_drag = button
				Input.mouse_mode = Input.MOUSE_MODE_CAPTURED
			elif button == _drag:
				_drag = MOUSE_BUTTON_NONE
				Input.mouse_mode = Input.MOUSE_MODE_HIDDEN if _clean else Input.MOUSE_MODE_VISIBLE
		elif event.pressed and button in [MOUSE_BUTTON_WHEEL_UP, MOUSE_BUTTON_WHEEL_DOWN]:
			var change := -2.0 if button == MOUSE_BUTTON_WHEEL_UP else 2.0
			current().fov = clampf(current().fov + change, 15.0, 105.0)
	elif event is InputEventMouseMotion and _drag != MOUSE_BUTTON_NONE:
		var motion: Vector2 = event.screen_relative * 0.003
		if _drag == MOUSE_BUTTON_LEFT:
			_orbit(-motion.x, motion.y)
		else:
			var shot := current()
			shot.rotation.x = clampf(shot.rotation.x - motion.y, -1.553, 1.553)
			shot.rotation.y -= motion.x


func _orbit(yaw: float, pitch: float) -> void:
	var pivot := Vector3(0, 1.0 if selected == 0 else 1.44, 0)
	var shot := current()
	var arm := shot.position - pivot
	var radius := maxf(arm.length(), 0.1)
	var elevation := clampf(asin(clampf(arm.y / radius, -1, 1)) + pitch, -1.553, 1.553)
	shot.rotation = Vector3(-elevation, atan2(arm.x, arm.z) + yaw, 0)
	shot.position = pivot + shot.basis.z * radius


func _axis(positive: int, negative: int) -> int:
	return int(_held.has(positive)) - int(_held.has(negative))


func _process(delta: float) -> void:
	var dt := minf(delta, 0.05)
	if automatic:
		_orbit(dt * 0.24, 0)
	elif not _held.is_empty():
		var shot := current()
		var direction := (shot.basis.x * _axis(KEY_D, KEY_A) + shot.basis.z * _axis(KEY_S, KEY_W)
				+ Vector3.UP * _axis(KEY_E, KEY_Q))
		var speed := 0.8 if _held.has(KEY_SHIFT) else 1.6
		shot.position += direction.limit_length() * speed * dt
