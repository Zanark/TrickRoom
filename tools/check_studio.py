"""Bounded real-Tk UI checks. Captures only this application's own synthetic window."""

from __future__ import annotations

import argparse
import json
import time
import tkinter as tk
from pathlib import Path
from tkinter import ttk
from unittest.mock import patch

import cv2
import numpy as np
from PIL import Image, ImageTk
from ui_capture import capture_own_window

from trickroom.models import default_model_directory
from trickroom.raster import close_renderer
from trickroom.studio import (
    IP_INPUT,
    LOCAL_INPUT,
    PRIMARY_SECTIONS,
    WORKSPACES,
    Studio,
    matching_controls,
)


def check(destination: Path, scale: float = 1.0) -> None:
    destination.mkdir(parents=True, exist_ok=True)
    root = tk.Tk()
    initial_scaling = float(root.tk.call("tk", "scaling"))
    root.tk.call("tk", "scaling", initial_scaling * scale)
    studio = Studio(root, default_model_directory(), demo=True)
    errors = []

    def callback_error(kind, value, traceback):
        errors.append(f"{kind.__name__}: {value}")

    root.report_callback_exception = callback_error
    replay = destination / "synthetic-input.avi"

    def pump(seconds: float) -> None:
        deadline = time.perf_counter() + seconds
        while time.perf_counter() < deadline:
            root.update()
            time.sleep(0.01)
        assert not errors, errors

    def connection_in_view() -> None:
        button, canvas = studio.connect_button, studio.controls_canvas
        assert button.winfo_ismapped()
        assert canvas.winfo_rooty() <= button.winfo_rooty()
        assert (
            button.winfo_rooty() + button.winfo_height()
            <= canvas.winfo_rooty() + canvas.winfo_height()
        ), (
            button.winfo_rooty(),
            button.winfo_height(),
            canvas.winfo_rooty(),
            canvas.winfo_height(),
        )
        assert (
            canvas.winfo_rootx() + canvas.winfo_width() <= root.winfo_rootx() + root.winfo_width()
        )

    def click_element(widget, suffix: str) -> None:
        point = next(
            (
                (x, y)
                for x in range(max(0, widget.winfo_width() - 28), widget.winfo_width())
                for y in range(widget.winfo_height())
                if widget.identify(x, y).endswith(suffix)
            ),
            None,
        )
        assert point is not None, suffix
        widget.event_generate("<ButtonPress-1>", x=point[0], y=point[1])
        widget.event_generate("<ButtonRelease-1>", x=point[0], y=point[1])
        pump(0.05)

    try:
        root.attributes("-topmost", True)
        pump(0.8)
        initial_geometry = root.geometry()
        assert studio.runtime is None and studio.demo
        assert studio._photo is not None
        assert studio.preview.winfo_width() >= 320
        assert "DEMO" in studio.mode_label.get()
        assert str(studio.video_button["state"]) == "normal"
        assert str(studio.replay_button["state"]) == "disabled"
        assert not studio.outline.get() and not studio.skeleton.get()
        assert not studio.find_panel.winfo_ismapped()
        assert not studio.auth_section.expanded and not studio.auth_section.body.winfo_ismapped()
        assert studio.source_entry.cget("show") and studio.password_entry.cget("show")
        connection_in_view()
        widget_heights = {
            "connect": studio.connect_button.winfo_height(),
            "source": studio.source_entry.winfo_height(),
            "navigation": studio.workspace_buttons["Start"].winfo_height(),
        }
        assert max(widget_heights.values()) <= 44 * scale, widget_heights
        font_linespace = int(
            root.tk.call(
                "font", "metrics", studio.design.style.lookup("TLabel", "font"), "-linespace"
            )
        )
        demo_state = (
            studio.runtime,
            studio.render_worker,
            studio._render_epoch,
            studio.source.get(),
            studio.camera_input.get(),
            studio.rotation.get(),
        )
        studio.set_theme("dark")
        pump(0.4)
        assert demo_state == (
            studio.runtime,
            studio.render_worker,
            studio._render_epoch,
            studio.source.get(),
            studio.camera_input.get(),
            studio.rotation.get(),
        )
        assert studio.demo
        dark_screenshot_captured = capture_own_window(root, destination / "studio-dark.png")
        dark_preview_green_pixels = None
        if dark_screenshot_captured:
            x = studio.preview.winfo_rootx() - root.winfo_rootx()
            y = studio.preview.winfo_rooty() - root.winfo_rooty()
            with Image.open(destination / "studio-dark.png") as image:
                pixels = np.asarray(
                    image.convert("RGB").crop(
                        (x, y, x + studio.preview.winfo_width(), y + studio.preview.winfo_height())
                    )
                ).astype(np.int16)
            dark_preview_green_pixels = int(
                np.count_nonzero(
                    (pixels[:, :, 1] > pixels[:, :, 0] + 20)
                    & (pixels[:, :, 1] > pixels[:, :, 2] + 20)
                )
            )
            assert dark_preview_green_pixels >= 100, "Synthetic stage missing from dark capture"
        cached_assets = dict(studio.design.images)
        studio.set_theme("light")
        studio.set_theme("dark")
        assert studio.design.images == cached_assets, "Theme changes regenerated cached assets"
        studio.set_theme("light")
        pump(0.1)
        root.attributes("-topmost", False)
        root.lift()
        pump(0.2)
        screenshot_captured = capture_own_window(root, destination / "studio-demo.png")
        assert list(studio.sections) == [
            "01 / INPUT",
            "02 / BLENDER MODEL",
            "03 / RIG MOTION",
            "04 / FACE RESPONSE",
            "05 / PRESENTATION",
            "06 / PRIVATE DEBUG WINDOWS",
            "07 / TRACKING INPUT",
            "08 / GHOST CAMERA",
            "09 / UNITY OUTPUT",
        ]
        assert {
            title for title, section in studio.sections.items() if section.expanded
        } == PRIMARY_SECTIONS
        assert studio.workspace_notebook.tab("current", "text") == "Start"
        assert str(studio.status_message["textvariable"]) == str(studio.message)

        def panel_heights():
            heights = {}
            for name in WORKSPACES:
                studio.show_workspace(name)
                pump(0.03)
                heights[name] = studio.controls_canvas.bbox("all")[3]
            studio.show_workspace("Start")
            pump(0.03)
            return heights

        initial_panel_height = panel_heights()
        source_widget = studio.source_entry
        studio.rotation.set("left")
        studio.face_gains["jaw_open"].set(1.7)
        studio.expand_sections_button.invoke()
        pump(0.1)
        expanded_panel_height = panel_heights()
        assert all(section.expanded for section in studio.sections.values())
        assert sum(initial_panel_height.values()) < sum(expanded_panel_height.values())
        for name, (_description, titles) in WORKSPACES.items():
            studio.show_workspace(name)
            pump(0.03)
            assert all(studio.sections[title].body.winfo_ismapped() for title in titles)
        studio.controls_canvas.yview_moveto(1)
        studio.collapse_sections_button.invoke()
        pump(0.1)
        collapsed_panel_height = panel_heights()
        assert max(collapsed_panel_height.values()) < max(expanded_panel_height.values()) * 0.3
        assert max(collapsed_panel_height.values()) <= studio.controls_canvas.winfo_height()
        assert studio.controls_canvas.yview()[0] == 0
        assert not any(section.body.winfo_ismapped() for section in studio.sections.values())
        for name, (_description, titles) in WORKSPACES.items():
            studio.show_workspace(name)
            pump(0.03)
            for first, following in zip(titles, titles[1:], strict=False):
                header = studio.sections[first].header
                actual = str(header.tk.call("tk_focusNext", str(header)))
                expected = str(studio.sections[following].header)
                assert actual == expected, (name, first, actual, expected)
        studio.show_workspace("Motion")
        pump(0.03)
        first_header = studio.sections["03 / RIG MOTION"].header
        next_header = studio.sections["04 / FACE RESPONSE"].header
        assert str(first_header.tk.call("tk_focusNext", str(first_header))) == str(next_header)
        assert studio.source_entry is source_widget
        assert studio.rotation.get() == "left" and studio.face_gains["jaw_open"].get() == 1.7
        face_section = studio.sections["04 / FACE RESPONSE"]
        face_section.header.invoke()
        pump(0.1)
        assert face_section.body.winfo_ismapped()
        assert sum(section.expanded for section in studio.sections.values()) == 1
        face_section.header.focus_force()
        face_section.header.event_generate("<KeyPress-Return>")
        pump(0.1)
        assert not face_section.expanded
        face_section.header.event_generate("<KeyPress-space>")
        face_section.header.event_generate("<KeyRelease-space>")
        pump(0.1)
        assert face_section.expanded
        studio.show_workspace("Start")
        pump(0.03)
        studio.sections["01 / INPUT"].set_expanded(True)
        studio.source_entry.focus_set()
        pump(0.05)
        studio.sections["01 / INPUT"].set_expanded(False)
        assert root.focus_get() == studio.sections["01 / INPUT"].header
        studio.collapse_sections_button.invoke()
        root.geometry("1020x720")
        pump(0.15)
        minimum_geometry = root.geometry()
        assert studio.controls_canvas.bbox("all")[3] <= studio.controls_canvas.winfo_height()
        collapsed_screenshot_captured = capture_own_window(
            root, destination / "studio-collapsed.png"
        )
        for name, (_description, titles) in WORKSPACES.items():
            studio.show_workspace(name)
            for title in titles:
                studio.sections[title].header.invoke()
                pump(0.02)
                assert studio.sections[title].body.winfo_ismapped()
        studio.show_workspace("Start")
        studio.camera_input.set(LOCAL_INPUT)
        studio.select_camera_input()
        pump(0.05)
        assert studio.local_source_fields.winfo_ismapped()
        assert not studio.ip_source_fields.winfo_ismapped()
        assert not studio.auth_section.winfo_ismapped()
        assert studio.mode_status.winfo_ismapped()
        assert studio.mode_status.winfo_width() >= studio.mode_status.winfo_reqwidth()
        assert studio.stop_button.winfo_width() >= studio.stop_button.winfo_reqwidth()
        assert studio.runtime is None and studio.demo
        studio.controls_canvas.yview_moveto(0)
        pump(0.05)
        connection_in_view()
        click_element(studio.camera_device_entry, "uparrow")
        assert studio.camera_device.get() == "1"
        click_element(studio.camera_device_entry, "downarrow")
        assert studio.camera_device.get() == "0"
        click_element(studio.camera_selector, "downarrow")
        popup = root.tk.call("ttk::combobox::PopdownWindow", str(studio.camera_selector))
        assert root.tk.call("winfo", "ismapped", popup)
        root.tk.call("event", "generate", root.tk.call("focus"), "<Escape>")
        pump(0.05)
        assert not root.tk.call("winfo", "ismapped", popup)
        assert studio.camera_input.get() == LOCAL_INPUT and studio.runtime is None
        studio.set_theme("dark")
        pump(0.15)
        studio.controls_canvas.yview_moveto(0)
        connection_in_view()
        dark_minimum_screenshot_captured = capture_own_window(
            root, destination / "studio-dark-minimum.png"
        )
        studio.set_theme("light")
        pump(0.1)
        assert studio.privacy_status.winfo_ismapped()
        assert (
            studio.privacy_status.winfo_rooty() + studio.privacy_status.winfo_height()
            <= root.winfo_rooty() + root.winfo_height()
        )
        minimum_screenshot_captured = capture_own_window(root, destination / "studio-minimum.png")
        studio.source.set("synthetic-private-marker")
        studio.username.set("synthetic-private-marker")
        studio.password.set("synthetic-private-marker")
        assert not matching_controls(studio._index_controls(), "synthetic-private-marker")
        studio.control_query.set("password")
        studio._activate_control()
        pump(0.05)
        assert studio.camera_input.get() == LOCAL_INPUT and studio.runtime is None
        assert "IP fields are hidden" in studio.control_search_info.get()
        studio.camera_input.set(IP_INPUT)
        studio.select_camera_input()
        studio.control_query.set("password")
        studio._activate_control()
        pump(0.05)
        assert root.focus_get() is studio.password_entry
        studio.source.set("")
        studio.username.set("")
        studio.password.set("")
        root.event_generate("<Control-f>")
        pump(0.05)
        assert root.focus_get() is studio.control_search
        root.event_generate("<Control-Key-4>")
        pump(0.03)
        assert studio.workspace_notebook.tab("current", "text") == "Outputs"
        root.event_generate("<Control-Key-3>")
        pump(0.03)
        assert studio.workspace_notebook.tab("current", "text") == "Motion"
        studio._focus_control_search()
        studio.ghost_enabled.set(True)
        studio.control_search.event_generate("<KeyPress-w>")
        pump(0.03)
        assert not studio._ghost_keys
        studio.control_query.set("jaw gain")
        studio.control_search.event_generate("<Down>")
        pump(0.03)
        assert root.focus_get() is studio.control_results
        studio.control_results.event_generate("<KeyPress-w>")
        pump(0.03)
        assert not studio._ghost_keys
        studio.ghost_enabled.set(False)
        studio.control_results.event_generate("<Return>")
        pump(0.05)
        assert studio.workspace_notebook.tab("current", "text") == "Motion"
        assert isinstance(root.focus_get(), ttk.Scale)
        assert studio.face_gains["jaw_open"].get() == 1.7
        slider = root.focus_get()
        assert slider.winfo_width() >= 120
        slider.event_generate(
            "<ButtonPress-1>",
            x=slider.winfo_width() // 4,
            y=slider.winfo_height() // 2,
        )
        slider.event_generate(
            "<ButtonRelease-1>",
            x=slider.winfo_width() // 4,
            y=slider.winfo_height() // 2,
        )
        pump(0.05)
        assert 0.25 <= studio.face_gains["jaw_open"].get() <= 3
        assert studio.face_gains["jaw_open"].get() != 1.7
        studio.face_gains["jaw_open"].set(1.7)
        assert studio.runtime is None
        studio._focus_control_search()
        studio.control_query.set("Unity")
        studio.control_search.event_generate("<Escape>")
        pump(0.03)
        assert studio.demo and not studio.control_query.get()
        assert not studio.control_result_frame.winfo_ismapped()
        assert not studio.debug_options["input"].get()
        advanced_screenshot_captured = capture_own_window(root, destination / "studio-motion.png")
        studio.debug_options["skeleton"].set(True)
        studio.toggle_debug("skeleton")
        debug_window = studio._debug_windows["skeleton"][0]
        studio.set_sections_expanded(False)
        pump(0.05)
        assert studio.debug_options["skeleton"].get() and debug_window.winfo_exists()
        studio.debug_options["skeleton"].set(False)
        studio.toggle_debug("skeleton")
        studio.debug_options["input"].set(True)
        studio.toggle_debug("input")
        pump(0.05)
        assert "RAW DEBUG ON" in studio.privacy_info.get() and studio.runtime is None
        assert studio.privacy_status.winfo_ismapped()
        assert (
            studio.privacy_status.winfo_rooty() + studio.privacy_status.winfo_height()
            <= root.winfo_rooty() + root.winfo_height()
        )
        raw_indicator_screenshot_captured = capture_own_window(
            root, destination / "studio-raw-indicator.png"
        )
        studio.debug_options["input"].set(False)
        studio.toggle_debug("input")
        assert "RAW CAMERA DEBUG OFF" in studio.privacy_info.get()
        studio.sections["01 / INPUT"].set_expanded(True)
        studio.show_workspace("Start")
        studio.rotation.set("none")
        studio.face_gains["jaw_open"].set(1)
        root.geometry(initial_geometry)
        for title, section in studio.sections.items():
            section.set_expanded(title in PRIMARY_SECTIONS)
        studio.show_workspace("Outputs")
        pump(0.1)
        assert studio.sections["09 / UNITY OUTPUT"].winfo_y() == 0
        output_screenshot_captured = capture_own_window(root, destination / "studio-outputs.png")
        studio.grid.set(False)
        pump(0.15)
        plain = ImageTk.getimage(studio._photo)
        assert plain.getpixel((5, plain.height // 2))[:3] == (10, 18, 28)
        studio.grid.set(True)
        pump(0.15)
        room = ImageTk.getimage(studio._photo)
        assert room.getpixel((5, room.height // 2))[:3] != (10, 18, 28)
        studio.crop_demo.set(True)
        pump(0.25)
        assert "PARTIAL BODY" in studio.body_info.get()
        studio.mirror.set(False)
        studio.outline.set(True)
        studio.skeleton.set(True)
        studio.detail.set(False)
        pump(0.2)
        studio.open_output()
        pump(0.4)
        assert studio._output_window.winfo_exists()
        assert studio._output_photo is not None
        studio._output_window.destroy()
        studio.source.set("not-a-camera")
        studio.connect()
        pump(0.1)
        assert studio.runtime is None
        assert "Source is not" in studio.message.get()
        studio.source.set("")
        studio.disconnect()
        pump(0.15)
        assert not studio.demo
        studio.start_demo()
        pump(0.2)
        assert studio.demo
        writer = cv2.VideoWriter(
            str(replay),
            cv2.VideoWriter_fourcc(*"MJPG"),
            15,
            (320, 240),
        )
        assert writer.isOpened()
        for _ in range(24):
            writer.write(np.full((240, 320, 3), (24, 35, 45), np.uint8))
        writer.release()
        with patch("trickroom.studio.filedialog.askopenfilename", return_value=str(replay)):
            studio.video_button.invoke()
        first_runtime = studio.runtime
        assert first_runtime.camera.source.kind == "file"
        assert not studio.demo
        assert str(studio.video_button["state"]) == "disabled"
        assert str(studio.replay_button["state"]) == "disabled"
        replay_epoch = studio._render_epoch
        rotation = studio.rotation.get()
        for theme in ("dark", "light"):
            studio.set_theme(theme)
            pump(0.03)
            assert studio.runtime is first_runtime and studio.runtime.alive
            assert studio._render_epoch == replay_epoch
            assert studio.rotation.get() == rotation
            assert studio.face_gains["jaw_open"].get() == 1
        studio.collapse_sections_button.invoke()
        assert studio.runtime is first_runtime and studio.runtime.alive
        studio.show_workspace("Outputs")
        studio.show_workspace("Debug")
        studio.control_query.set("jaw gain")
        studio._activate_control()
        pump(0.05)
        assert studio.runtime is first_runtime and studio.runtime.alive
        assert not studio.debug_options["input"].get()
        deadline = time.perf_counter() + 8
        saw_replay_label = studio.mode_label.get().startswith("VIDEO REPLAY")
        while time.perf_counter() < deadline and studio.runtime.status.state != "ENDED":
            pump(0.1)
            saw_replay_label |= studio.mode_label.get().startswith("VIDEO REPLAY")
            assert studio.runtime.status.state != "ERROR", studio.runtime.status.message
        pump(0.25)
        assert studio.runtime.status.state == "ENDED"
        assert studio.runtime.status.frames >= 5
        assert studio.runtime.status.face_frames == studio.runtime.status.body_frames == 0
        assert studio.mode_label.get() == "REPLAY ENDED"
        assert saw_replay_label and studio.runtime.input_preview is None
        cleanup_deadline = time.perf_counter() + 4
        while time.perf_counter() < cleanup_deadline and (
            studio.runtime.alive or str(studio.connect_button["state"]) != "normal"
        ):
            pump(0.1)
        assert not studio.runtime.alive, "Replay worker failed to finish model cleanup."
        assert str(studio.connect_button["state"]) == "normal"
        assert str(studio.replay_button["state"]) == "normal"
        studio.replay_button.invoke()
        assert studio.runtime is not first_runtime and not studio.demo
        assert studio.runtime.camera.source.kind == "file"
        deadline = time.perf_counter() + 8
        while studio.runtime.status.frames < 3 and time.perf_counter() < deadline:
            pump(0.1)
            assert studio.runtime.status.state != "ERROR", studio.runtime.status.message
        assert studio.runtime.status.frames >= 3
        assert studio.runtime.input_preview is None
        studio.disconnect()
        pump(0.15)
        studio.close()
        root.update()
    finally:
        studio.render_worker.close()
        studio.render_worker.join(6)
        assert not studio.render_worker.alive
        if studio.runtime is not None:
            studio.runtime.stop()
            studio.runtime.join()
        replay.unlink(missing_ok=True)
        close_renderer()
        try:
            root.destroy()
        except tk.TclError:
            pass
    report = {
        "checks": [
            "native-window-render",
            "demo-labelled-no-camera",
            "cropped-body-status",
            "presentation-controls",
            "reference-avatar-defaults-and-optional-diagnostics",
            "perspective-room-toggle",
            "clean-output-window",
            "invalid-source-no-camera",
            "disconnect",
            "restart-demo",
            "actual-model-synthetic-replay-and-eof-controls",
            "recorded-video-picker-and-labelled-test-view",
            "replay-last-video-with-new-worker",
            "all-nine-sections-and-five-native-workspaces",
            "control-finder-static-labels-and-source-auth-exclusion",
            "discovery-never-selects-source-or-runs-action",
            "hidden-IP-field-guidance-and-password-focus",
            "search-shortcuts-do-not-steer-camera-or-disconnect",
            "numeric-gain-focus-and-preserved-value",
            "source-specific-fields-with-no-camera-opened",
            "persistent-session-and-body-face-status",
            "persistent-raw-debug-opt-in-indicator",
            "bulk-collapse-and-minimum-window-scroll-bounds",
            "section-keyboard-and-focus-behavior",
            "collapsed-controls-preserve-values-and-active-replay",
            "workspace-navigation-and-discovery-preserve-active-replay",
            "folding-debug-controls-keeps-open-windows",
            "compact-native-control-geometry",
            "connection-visible-normal-and-minimum",
            "native-dropdown-and-spinbox-pointer-bindings",
            "native-rounded-slider-pointer-binding",
            "light-dark-switch-preserves-demo-and-active-replay",
            "optional-auth-disclosure-and-masked-fields",
            "progressive-control-finder-and-keyboard-reveal",
            "close",
        ],
        "callback_errors": errors,
        "passed": True,
        "owner_camera_opened": False,
        "screenshot_captured": screenshot_captured,
        "collapsed_screenshot_captured": collapsed_screenshot_captured,
        "minimum_screenshot_captured": minimum_screenshot_captured,
        "advanced_screenshot_captured": advanced_screenshot_captured,
        "output_screenshot_captured": output_screenshot_captured,
        "raw_indicator_screenshot_captured": raw_indicator_screenshot_captured,
        "dark_screenshot_captured": dark_screenshot_captured,
        "dark_preview_green_pixels": dark_preview_green_pixels,
        "dark_minimum_screenshot_captured": dark_minimum_screenshot_captured,
        "native_control_heights": widget_heights,
        "initial_tk_scaling": initial_scaling,
        "initial_window_geometry": initial_geometry,
        "minimum_window_geometry": minimum_geometry,
        "startup_scale_multiplier": scale,
        "native_font_linespace": font_linespace,
        "panel_heights": {
            "initial": initial_panel_height,
            "all_expanded": expanded_panel_height,
            "all_collapsed": collapsed_panel_height,
        },
        "control_catalog": [
            {"workspace": name, "section": control.section, "label": control.label}
            for name, (_description, titles) in WORKSPACES.items()
            for control in studio._control_catalog
            if control.section in titles
        ],
        "user_approval_claimed": False,
    }
    (destination / "studio-report.json").write_text(
        json.dumps(report, indent=2) + "\n", encoding="utf-8"
    )
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=Path(".local/ui-check"))
    parser.add_argument("--scale", type=float, choices=(1.0, 1.5, 2.0), default=1.0)
    arguments = parser.parse_args()
    check(arguments.output, arguments.scale)
