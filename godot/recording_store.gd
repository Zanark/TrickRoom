extends RefCounted
## Both recorders reserve new directories. Only finished files appear in the library.

const KINDS := ["", "Demo", "Replay", "Live"]
const RESERVE_BYTES := 32 * 1024 * 1024


static func directory(root: String, category: String, create := false) -> DirAccess:
	# Do not follow redirected recording folders out of the project.
	var local := root.get_base_dir()
	var current := DirAccess.open(local.get_base_dir())
	for name in [local.get_file(), root.get_file(), category]:
		if not current or current.is_link(name):
			return null
		if not current.dir_exists(name) and (not create or current.make_dir(name) != OK):
			return null
		if current.change_dir(name) != OK:
			return null
	return current


static func is_take(root: String, path: String) -> bool:
	var name := path.get_base_dir().get_file()
	if name.is_empty() or name in [".", ".."] or not name.is_valid_filename():
		return false
	var expected := root.path_join("Takes").path_join(name).path_join("Motion.trtake")
	if path != expected:
		return false
	var parent := directory(root, "Takes")
	return (parent != null and not parent.is_link(name) and parent.change_dir(name) == OK
			and not parent.is_link("Motion.trtake") and parent.file_exists("Motion.trtake"))


static func reserve(root: String, category: String, label: String) -> String:
	var parent := directory(root, category, true)
	if not parent or parent.get_space_left() < RESERVE_BYTES:
		return ""
	var date := Time.get_datetime_string_from_system(false, true).replace(":", "-")
	var name := "%s %s %08x" % [date, label, randi()]
	if parent.make_dir(name) != OK:
		return ""
	return root.path_join(category).path_join(name)


static func has_space(folder: String) -> bool:
	var current := DirAccess.open(folder)
	return current != null and current.get_space_left() >= RESERVE_BYTES


static func publish(file: FileAccess, path: String, expected: int) -> bool:
	file.flush()
	var complete := file.get_error() == OK and file.get_length() == expected
	file.close()
	return (complete and not FileAccess.file_exists(path)
			and DirAccess.rename_absolute(path + ".part", path) == OK)
