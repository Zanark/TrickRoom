from unittest.mock import Mock

from trickroom.studio import IP_INPUT, LOCAL_INPUT, ControlLink, Studio, matching_controls


def test_finder_matches_all_words_across_task_and_control_labels():
    control = ControlLink("04 / FACE RESPONSE", "Jaw gain", Mock())
    assert matching_controls((control,), " MOTION  jaw GAIN ") == [control]
    assert not matching_controls((control,), "jaw Unity")
    assert not matching_controls((control,), "   ")


def test_finder_prioritizes_control_names_and_supports_static_aliases():
    camera = ControlLink("08 / GHOST CAMERA", "Field of view", Mock(), "FOV lens")
    output = ControlLink("05 / PRESENTATION", "Mirror output", Mock())
    unity = ControlLink("09 / UNITY OUTPUT", "Start Unity output", Mock(), "stop sender")
    port = ControlLink("09 / UNITY OUTPUT", "Loopback port", Mock())
    assert matching_controls((camera,), "fov") == [camera]
    assert matching_controls((output, unity), "unity stop") == [unity]
    assert matching_controls((port, unity), "unity") == [unity, port]
    assert matching_controls((unity, output), "mirror") == [output]


def test_finder_never_reads_widget_values_or_invokes_commands():
    widget = Mock()
    widget.cget.side_effect = AssertionError("Search must not read private widget values")
    widget.invoke.side_effect = AssertionError("Discovery must not run a control")
    control = ControlLink("01 / INPUT", "Password", widget)
    assert matching_controls((control,), "password") == [control]
    assert not matching_controls((control,), "private-value")
    widget.cget.assert_not_called()
    widget.invoke.assert_not_called()


def test_changing_workspace_preserves_running_input_and_releases_camera_keys():
    studio = Studio.__new__(Studio)
    studio.workspace_notebook = Mock()
    studio.workspace_notebook.tab.return_value = "Motion"
    studio.workspace_canvases = {"Motion": Mock()}
    studio.release_pointer = Mock()
    runtime = studio.runtime = Mock()
    studio._render_epoch = 17
    studio._workspace_changed()
    assert studio.runtime is runtime and studio._render_epoch == 17
    assert studio.controls_canvas is studio.workspace_canvases["Motion"]
    studio.release_pointer.assert_called_once_with()
    runtime.stop.assert_not_called()


def test_revealing_hidden_source_field_does_not_change_source_or_start_input():
    studio = Studio.__new__(Studio)
    studio.control_query = Mock()
    studio.show_workspace = Mock()
    studio.root = Mock()
    studio.control_search_info = Mock()
    section = Mock()
    studio.sections = {"01 / INPUT": section}
    widget = Mock()
    widget.winfo_ismapped.return_value = False
    studio.camera_input = Mock()
    studio.connect = Mock()
    studio.reveal_control(ControlLink("01 / INPUT", "Password", widget))
    studio.show_workspace.assert_called_once_with("Start")
    section.set_expanded.assert_called_once_with(True)
    section.header.focus_set.assert_called_once_with()
    studio.camera_input.set.assert_not_called()
    studio.connect.assert_not_called()


def test_search_escape_clears_only_search_and_keeps_the_session():
    studio = Studio.__new__(Studio)
    studio.control_query = Mock()
    studio.control_search = Mock()
    studio.disconnect = Mock()
    assert studio._close_control_search() == "break"
    studio.control_query.set.assert_called_once_with("")
    studio.control_search.focus_set.assert_called_once_with()
    studio.disconnect.assert_not_called()


def test_enlarged_setup_minimum_keeps_the_taller_ip_connection_visible():
    studio = Studio.__new__(Studio)
    studio.root = Mock()
    studio.root.winfo_height.return_value = 900
    studio.root.winfo_width.return_value = 1440
    studio.root.winfo_screenheight.return_value = 1080
    studio.controls_canvas = Mock()
    studio.controls_canvas.winfo_ismapped.return_value = True
    studio.controls_canvas.winfo_height.return_value = 350
    studio.controls_canvas.winfo_rooty.return_value = 100
    studio.connect_button = Mock()
    studio.connect_button.winfo_rooty.return_value = 445
    studio.connect_button.winfo_height.return_value = 60
    studio.camera_input = Mock()
    studio.camera_input.get.return_value = IP_INPUT
    studio.local_source_fields = Mock()
    studio.local_source_fields.winfo_reqheight.return_value = 50
    studio.ip_source_fields = Mock()
    studio.ip_source_fields.winfo_height.return_value = 130
    studio._fit_setup_layout()
    studio.root.minsize.assert_called_once_with(1020, 963)
    studio.root.geometry.assert_called_once_with("1440x963")


def test_setup_sizing_waits_for_native_mapping():
    studio = Studio.__new__(Studio)
    studio.root = Mock()
    studio.controls_canvas = Mock()
    studio.controls_canvas.winfo_ismapped.return_value = False
    studio._setup_layout_fitted = False
    studio._fit_setup_layout()
    assert studio.root.mock_calls == []
    assert not studio._setup_layout_fitted


def test_finding_ip_auth_opens_its_disclosure_without_connecting():
    studio = Studio.__new__(Studio)
    studio.control_query = Mock()
    studio.show_workspace = Mock()
    studio.root = Mock()
    studio._ensure_control_visible = Mock()
    studio.find_panel = Mock()
    studio.camera_input = Mock()
    studio.camera_input.get.return_value = IP_INPUT
    studio.auth_section = Mock()
    studio.auth_section.__str__ = Mock(return_value=".auth")
    studio.sections = {"01 / INPUT": Mock()}
    studio.connect = Mock()
    widget = Mock()
    widget.__str__ = Mock(return_value=".auth.password")
    widget.winfo_ismapped.return_value = True
    studio.reveal_control(ControlLink("01 / INPUT", "Password", widget))
    studio.auth_section.set_expanded.assert_called_once_with(True)
    widget.focus_set.assert_called_once_with()
    studio.find_panel.pack_forget.assert_called_once_with()
    studio.find_panel.pack.assert_not_called()
    studio.camera_input.set.assert_not_called()
    studio.connect.assert_not_called()


def test_finding_hidden_local_auth_does_not_open_or_select_ip():
    studio = Studio.__new__(Studio)
    studio.control_query = Mock()
    studio.show_workspace = Mock()
    studio.root = Mock()
    studio.control_search_info = Mock()
    studio.find_panel = Mock()
    studio.section_actions = Mock()
    studio.camera_input = Mock()
    studio.camera_input.get.return_value = LOCAL_INPUT
    studio.auth_section = Mock()
    studio.auth_section.__str__ = Mock(return_value=".auth")
    studio.sections = {"01 / INPUT": Mock()}
    studio.connect = Mock()
    widget = Mock()
    widget.__str__ = Mock(return_value=".auth.password")
    widget.winfo_ismapped.return_value = False
    studio.reveal_control(ControlLink("01 / INPUT", "Password", widget))
    studio.auth_section.set_expanded.assert_not_called()
    studio.find_panel.pack.assert_called_once_with(fill="x", before=studio.section_actions)
    studio.camera_input.set.assert_not_called()
    studio.connect.assert_not_called()
