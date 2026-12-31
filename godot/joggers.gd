extends RefCounted
## Two damped cloth points on a private garment skin. Never edit the imported binds.

const MAX_SLACK := 0.025
const FREQUENCY := 16.0
const DAMPING := 16.0

var mesh: MeshInstance3D
var _original: Skin
var _cloth: Skin
var _skeleton: Skeleton3D
var _legs: Array[Leg] = []
var _required := 0
var _generation := -1


class Leg:
	var thigh: int
	var shin: int
	var foot: int
	var upper_slot: int
	var lower_slot: int
	var previous: Vector3
	var displacement := Vector3.ZERO
	var velocity := Vector3.ZERO

	func anchor(rig: Skeleton3D) -> Vector3:
		var knee := rig.get_bone_global_pose(shin).origin
		return knee.lerp(rig.get_bone_global_pose(foot).origin, 0.3)


func bind(actor) -> void:
	_skeleton = actor.skeleton
	for side in [".L", ".R"]:
		var leg := Leg.new()
		leg.thigh = _skeleton.find_bone("UpperLeg" + side)
		leg.shin = _skeleton.find_bone("LowerLeg" + side)
		leg.foot = _skeleton.find_bone("Foot" + side)
		for bone in [leg.thigh, leg.shin, leg.foot]:
			var role: int = actor.bones.find(bone)
			if role < 0:
				return
			if bone != leg.foot:
				_required |= 1 << role
		_legs.append(leg)
	var hips: int = actor.bones.find(_skeleton.find_bone("Hips"))
	if hips < 0:
		return
	var allowed := _required | (1 << hips)
	for surface in actor._surfaces:
		var candidate: MeshInstance3D = surface.mesh
		if (candidate.mesh.get_surface_count() != 1 or (surface.used & _required) != _required
				or surface.used & ~allowed):
			continue
		var label := (str(candidate.name) + " " + candidate.get_active_material(0).resource_name).to_lower()
		if not ("jogger" in label or "cargo" in label or "trouser" in label or "pants" in label):
			continue
		var slots := {}
		for i in candidate.skin.get_bind_count():
			slots[candidate.skin.get_bind_bone(i)] = i
		for leg in _legs:
			leg.upper_slot = slots[leg.thigh]
			leg.lower_slot = slots[leg.shin]
		mesh = candidate
		_original = mesh.skin
		_required = allowed
		return


func eligible(mask: int) -> bool:
	return mesh != null and (mask & _required) == _required


func reset() -> void:
	if _generation < 0:
		return
	mesh.skin = _original
	_generation = -1
	for leg in _legs:
		leg.velocity = Vector3.ZERO
		leg.displacement = Vector3.ZERO


func offsets() -> PackedVector3Array:
	var result := PackedVector3Array()
	if _generation >= 0:
		for leg in _legs:
			result.append(leg.displacement)
	return result


func replay(mask: int, recorded: PackedVector3Array) -> void:
	if not eligible(mask) or recorded.size() != _legs.size():
		reset()
		return
	if _generation < 0:
		_cloth = _original.duplicate()
		mesh.skin = _cloth
		_generation = 0
	for i in _legs.size():
		var leg := _legs[i]
		leg.displacement = recorded[i]
		_offset(leg.upper_slot, leg.thigh, leg.shin, recorded[i], false)
		_offset(leg.lower_slot, leg.shin, leg.foot, recorded[i], true)


func step_demo(seconds: float) -> void:
	# This is an explicit synthetic pose, separate from the cloth solver.
	for i in _legs.size():
		var leg := _legs[i]
		var lift := maxf(0, sin(seconds * TAU / 1.6 + i * PI))
		_bend(leg.thigh, -0.58 * lift)
		_bend(leg.shin, 0.9 * lift)


func _bend(bone: int, angle: float) -> void:
	var axis := _skeleton.get_bone_global_rest(bone).basis.inverse() * Vector3.RIGHT
	var rest := _skeleton.get_bone_rest(bone).basis.get_rotation_quaternion()
	_skeleton.set_bone_pose_rotation(bone, (rest * Quaternion(axis.normalized(), angle)).normalized())


func simulate(delta: float, strength: float, generation: int) -> void:
	if delta <= 0 or delta > 0.1:
		reset()
		return
	if generation != _generation:
		reset()
		_cloth = _original.duplicate()
		mesh.skin = _cloth
		_generation = generation
		for leg in _legs:
			leg.previous = leg.anchor(_skeleton)
		return
	var steps := ceili(delta * 60.0)
	var dt := delta / steps
	for leg in _legs:
		var target := leg.anchor(_skeleton)
		var movement := target - leg.previous
		leg.previous = target
		if movement.length() > 0.3:
			reset()
			return
		var span := (_skeleton.get_bone_global_pose(leg.foot).origin
				- _skeleton.get_bone_global_pose(leg.thigh).origin).normalized()
		leg.displacement -= movement.slide(span) * 0.25 * strength
		for _i in steps:
			leg.velocity -= (FREQUENCY * FREQUENCY * leg.displacement + DAMPING * leg.velocity) * dt
			leg.displacement = (leg.displacement + leg.velocity * dt).limit_length(MAX_SLACK)
		_offset(leg.upper_slot, leg.thigh, leg.shin, leg.displacement, false)
		_offset(leg.lower_slot, leg.shin, leg.foot, leg.displacement, true)


func _offset(slot: int, bone: int, child: int, displacement: Vector3, pin_end: bool) -> void:
	# Linear falloff: the same displacement at both knee ends, zero at hip and ankle.
	var local := _skeleton.get_bone_global_pose(bone).basis.inverse() * displacement
	var axis := _skeleton.get_bone_rest(child).origin
	var gradient := axis / axis.length_squared() * (-1.0 if pin_end else 1.0)
	var shear := Basis(Vector3.RIGHT + local * gradient.x, Vector3.UP + local * gradient.y,
			Vector3.BACK + local * gradient.z)
	var correction := Transform3D(shear, local if pin_end else Vector3.ZERO)
	_cloth.set_bind_pose(slot, correction * _original.get_bind_pose(slot))
