extends RefCounted
## One outstanding TRP1 pull. No blocking reads, background queues or clock synchronization.

const HEADER := 104
const NODE_BYTES := 17
const MAX_RTT_MS := 200
const STALE_MS := 600
const RECONNECT_MS := 250

var status := "Waiting for Studio"
var accepted := 0
var last: Dictionary = {}
var _peer: StreamPeerTCP
var _port: int
var _rig: PackedByteArray
var _nodes: int
var _shapes: int
var _size: int
var _retry_at := 0
var _started := 0
var _nonce := 0
var _pending := false
var _buffer := PackedByteArray()


func _init(port: int, digest: String, nodes: int, shapes: int) -> void:
	_port = port
	_rig = digest.hex_decode()
	_nodes = nodes
	_shapes = shapes
	_size = HEADER + nodes * NODE_BYTES + shapes * 4


func _drop(reason: String, now: int) -> void:
	if _peer:
		_peer.disconnect_from_host()
	_peer = null
	_buffer.clear()
	_pending = false
	last = {}
	_retry_at = now + RECONNECT_MS
	status = reason


func suspend() -> void:
	_drop("Returning to Studio", Time.get_ticks_msec())


func _request(now: int) -> void:
	var request := "TRQ1".to_ascii_buffer()
	request.resize(12)
	_nonce += 1
	request.encode_u64(4, _nonce)
	var sent := _peer.put_partial_data(request)
	if sent[0] != OK or sent[1] != request.size():
		_drop("Studio disconnected", now)
		return
	_started = now
	_pending = true


func poll() -> Dictionary:
	var now := Time.get_ticks_msec()
	if not _peer:
		if now < _retry_at:
			return {}
		_peer = StreamPeerTCP.new()
		_started = now
		if _peer.connect_to_host("127.0.0.1", _port) != OK:
			_drop("Waiting for Studio", now)
		return {}
	if _peer.poll() != OK or now - _started > MAX_RTT_MS:
		_drop("Link interrupted", now)
		return {}
	if _peer.get_status() == StreamPeerTCP.STATUS_CONNECTING:
		return {}
	if _peer.get_status() != StreamPeerTCP.STATUS_CONNECTED:
		_drop("Waiting for Studio", now)
		return {}
	if not _pending:
		_peer.set_no_delay(true)
		_request(now)
		return {}
	var count := _peer.get_available_bytes()
	if count <= 0:
		return {}
	var part := _peer.get_partial_data(mini(count, _size + 4 - _buffer.size()))
	if part[0] != OK:
		_drop("Studio disconnected", now)
		return {}
	_buffer.append_array(part[1])
	if _buffer.size() >= 4 and _buffer.decode_u32(0) != _size:
		_drop("Wrong rig or packet size", now)
		return {}
	if _buffer.size() < _size + 4:
		return {}
	var frame := decode(_buffer.slice(4), _nonce, _started)
	_buffer.clear()
	if frame.is_empty():
		_drop("Rejected pose or rig", now)
		return {}
	last = frame
	accepted += 1
	status = ["", "Demo", "Replay", "Live"][int(frame.kind)]
	_request(now)
	return last


func fresh(now: int) -> bool:
	# Count the full pull RTT and subsequent residence, not the source media timestamp.
	return not last.is_empty() and now - last.started + last.age_ms <= STALE_MS


func decode(data: PackedByteArray, nonce: int, started: int) -> Dictionary:
	if data.size() != _size or data.slice(0, 4) != "TRP1".to_ascii_buffer():
		return {}
	var flags := data.decode_u16(6)
	var session := data.slice(8, 24)
	if (data.decode_u16(4) != 1 or flags not in [1, 2, 3, 17, 18, 19]
			or session.count(0) == 16 or data.slice(24, 56) != _rig
			or data.decode_u64(68) != nonce or data.decode_u16(100) != _nodes
			or data.decode_u16(102) != _shapes):
		return {}
	var generation := data.decode_u32(56)
	var sequence := data.decode_u64(60)
	var sample := data.decode_u64(76)
	var stamp := data.decode_double(84)
	var age := data.decode_float(92)
	var cost := data.decode_float(96)
	var kind := flags & 3
	var face := (flags & 16) != 0
	if (sequence <= 0 or sample < 0 or not is_finite(stamp) or stamp < 0
			or not is_finite(age) or age < 0 or not is_finite(cost) or cost < 0):
		return {}
	if not last.is_empty() and (session != last.session or kind != last.kind
			or sequence <= last.sequence or generation < last.generation
			or (generation == last.generation and (sample < last.sample or stamp < last.stamp))):
		return {}
	var rotations: Array[Quaternion] = []
	var mask := 0
	var offset := HEADER
	for i in _nodes:
		# TRP1 reflects glTF X for Unity. Godot and the GLB use the original basis.
		var q := Quaternion(data.decode_float(offset), -data.decode_float(offset + 4),
				-data.decode_float(offset + 8), data.decode_float(offset + 12))
		var valid := data[offset + 16]
		if valid > 1 or not q.is_finite() or absf(q.length_squared() - 1.0) > 0.002:
			return {}
		rotations.append(q.normalized())
		mask |= valid << i
		offset += NODE_BYTES
	var weights := data.slice(offset).to_float32_array()
	for weight in weights:
		if not is_finite(weight) or weight < 0 or weight > 1 or (not face and weight != 0):
			return {}
	return {
		"session": session, "kind": kind, "generation": generation, "sequence": sequence,
		"sample": sample, "stamp": stamp, "started": started, "age_ms": age * 1000.0,
		"rotations": rotations, "mask": mask, "face": face, "weights": weights,
	}
