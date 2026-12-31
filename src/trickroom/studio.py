"""Synthetic presentation plus isolated, explicitly enabled private diagnostic windows."""

from __future__ import annotations

import json
import math
import queue
import re
import threading
import time
import tkinter as tk
from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass, replace
from pathlib import Path
from tkinter import filedialog, ttk
from tkinter.scrolledtext import ScrolledText

import cv2
from PIL import Image, ImageTk

from trickroom import debug_views
from trickroom.assets.gltf import load_asset
from trickroom.assets.motion import MotionOptions
from trickroom.assets.presentation import camera_batches
from trickroom.assets.profile import AssetError
from trickroom.assets.retarget import AvatarInstance
from trickroom.assets.types import Asset
from trickroom.bridge.studio import BridgeInput, StudioBridge
from trickroom.camera import Source
from trickroom.demo import demo_observation
from trickroom.face_response import CHANNELS, FaceResponse
from trickroom.ghostcam import MAX_FOV, MIN_FOV, CameraCommand, GhostCamera
from trickroom.graphics_worker import GraphicsWorker
from trickroom.raster import draw_textured
from trickroom.render import Renderer, StageOptions
from trickroom.room import camera_room
from trickroom.runtime import Runtime
from trickroom.state import Observation
from trickroom.ui_theme import THEME_NAMES, StudioTheme

IP_INPUT = "IP Webcam / video file"
LOCAL_INPUT = "Laptop / USB camera"

WORKSPACES = {
    "Start": (
        "1. Choose a source and Connect, or try the camera-free demo.",
        ("01 / INPUT",),
    ),
    "Avatar": (
        "Choose the Studio avatar. External stages have their own characters.",
        ("02 / BLENDER MODEL",),
    ),
    "Motion": (
        "Tune body motion and facial response. Calibration is session-only.",
        ("03 / RIG MOTION", "04 / FACE RESPONSE"),
    ),
    "Outputs": (
        "2. Send motion to the stage, open clean output, or adjust the Studio view.",
        ("09 / UNITY OUTPUT", "05 / PRESENTATION", "08 / GHOST CAMERA"),
    ),
    "Debug": (
        "Inspect detections, not assumed rig accuracy. Raw camera is private opt-in.",
        ("07 / TRACKING INPUT", "06 / PRIVATE DEBUG WINDOWS"),
    ),
}
WORKSPACE_TITLES = {
    "Start": "Camera setup",
    "Avatar": "Your avatar",
    "Motion": "Motion & expression",
    "Outputs": "Output studio",
    "Debug": "Tracking inspector",
}
SECTION_TITLES = {
    "01 / INPUT": "Camera & input",
    "02 / BLENDER MODEL": "Blender model",
    "03 / RIG MOTION": "Body motion",
    "04 / FACE RESPONSE": "Facial response",
    "05 / PRESENTATION": "Stage appearance",
    "06 / PRIVATE DEBUG WINDOWS": "Private debug views",
    "07 / TRACKING INPUT": "Detection details",
    "08 / GHOST CAMERA": "Fly the camera",
    "09 / UNITY OUTPUT": "Unity connection",
}
SECTION_WORKSPACES = {
    section: name for name, (_description, sections) in WORKSPACES.items() for section in sections
}
PRIMARY_SECTIONS = {
    "01 / INPUT",
    "02 / BLENDER MODEL",
    "03 / RIG MOTION",
    "05 / PRESENTATION",
    "07 / TRACKING INPUT",
    "09 / UNITY OUTPUT",
}
CONTROL_ALIASES = {
    "Camera source": "laptop USB local IP Webcam phone",
    "Device number": "local laptop USB camera device index",
    "Rotate input:": "rotation orientation left right 180",
    "Rig coordinates": "world image",
    "Animation mode": "live bind clip",
    "Field of view": "FOV lens",
    "Loopback port": "localhost TCP connection",
    "Start Unity output": "stop sender bridge",
    "Start Godot output": "stop sender bridge",
    "Jaw gain": "mouth jaw open",
}


@dataclass(frozen=True)
class ControlLink:
    section: str
    label: str
    widget: tk.Widget
    keywords: str = ""


def matching_controls(controls: tuple[ControlLink, ...], query: str) -> list[ControlLink]:
    words = query.casefold().split()
    if not words:
        return []
    matches = [
        control
        for control in controls
        if all(
            word
            in (
                f"{control.label} {control.section} {SECTION_WORKSPACES[control.section]} "
                f"{control.keywords}"
            ).casefold()
            for word in words
        )
    ]
    return sorted(
        matches,
        key=lambda control: (
            not all(word in control.label.casefold() for word in words),
            control.section,
            control.label,
        ),
    )


def format_replay_time(seconds: float) -> str:
    if not math.isfinite(seconds) or seconds < 0:
        return "--:--"
    minutes, seconds = divmod(int(seconds), 60)
    hours, minutes = divmod(minutes, 60)
    return f"{hours}:{minutes:02}:{seconds:02}" if hours else f"{minutes:02}:{seconds:02}"


class CollapsibleSection(ttk.Frame):
    def __init__(
        self, parent, title: str, *, expanded: bool = False, theme: StudioTheme | None = None
    ) -> None:
        super().__init__(parent)
        self.title = title
        self.theme = theme
        self.expanded = expanded
        self.header = ttk.Button(
            self, style="Section.TButton", command=self.toggle, takefocus=True, compound="left"
        )
        self.header.pack(fill="x")
        self.header.bind("<Return>", self._toggle_from_keyboard)
        self.body = ttk.Frame(self, padding=(6, 8, 6, 16))
        self.set_expanded(expanded)

    def set_expanded(self, expanded: bool) -> None:
        if not expanded:
            focused = self.focus_get()
            if focused is not None and (
                focused is self.body or str(focused).startswith(str(self.body) + ".")
            ):
                self.header.focus_set()
        self.expanded = expanded
        self.refresh_theme()
        if expanded:
            self.body.pack(fill="x")
        else:
            self.body.pack_forget()

    def refresh_theme(self) -> None:
        self.header.configure(text=SECTION_TITLES.get(self.title, self.title))
        if self.theme is not None:
            self.header.configure(
                image=self.theme.icon("down" if self.expanded else "right", size=16)
            )

    def toggle(self) -> None:
        self.set_expanded(not self.expanded)

    def _toggle_from_keyboard(self, _event) -> str:
        self.toggle()
        return "break"


class Studio:
    godot_rig: Asset | None = None
    engine = "Unity"

    def __init__(
        self,
        root: tk.Tk,
        models: Path,
        *,
        source: str = "",
        rotation: str = "none",
        mirror: bool = True,
        demo: bool = True,
        tracking_size: int = 768,
        avatar: Path | None = None,
        avatar_profile: Path | None = None,
        avatar_mode: str = "live",
        rig_motion: bool = True,
        rig_space: str = "world",
        relax_missing: bool = False,
        rig_constraints: bool = True,
        face_response: bool = False,
        godot_rig: Asset | None = None,
    ) -> None:
        self.root = root
        self.godot_rig = godot_rig
        self.engine = "Godot" if godot_rig is not None else "Unity"
        self.models = models
        self.tracking_size = tracking_size
        self.renderer = Renderer()
        self.rig_motion = tk.BooleanVar(value=rig_motion)
        self.rig_space = tk.StringVar(value=rig_space)
        self.relax_missing = tk.BooleanVar(value=relax_missing)
        self.rig_constraints = tk.BooleanVar(value=rig_constraints)
        self.motion_info = tk.StringVar(value="Rig motion requires an imported GLB.")
        self.face_shaping = tk.BooleanVar(value=face_response)
        self.face_response_info = tk.StringVar()
        self.face_gains = {name: tk.DoubleVar(value=1) for name in CHANNELS}
        self._model_thread: threading.Thread | None = None
        self._model_pending = False
        self._model_generation = 0
        self._model_results = queue.Queue(maxsize=1)
        self._model_report = None
        self._model_commit = None
        self.model_info = tk.StringVar(value="Built-in reference character")
        self.model_profile = tk.StringVar(value=str(avatar_profile) if avatar_profile else "")
        self.model_mode = tk.StringVar(value="live")
        self.runtime: Runtime | None = None
        self.demo = demo
        self._demo_start = time.perf_counter()
        self._closing = False
        self._shutdown_started = 0.0
        self.exit_code = 0
        self._disconnecting = False
        self._tick_id: str | None = None
        self._setup_layout_fitted = False
        self._render_tick_id: str | None = None
        self._render_epoch = 0
        self._render_commands = []
        self._draw_pending = None
        self._displayed = {}
        self._view_due = dict.fromkeys(("preview", "output", *debug_views.TITLES), 0.0)
        self._last_telemetry = 0.0
        self._output_window: tk.Toplevel | None = None
        self._output_label: ttk.Label | None = None
        self._photo = None
        self._output_photo = None
        self._render_fps = 0.0
        self._last_tick = 0.0
        self.debug_options = {name: tk.BooleanVar(value=False) for name in debug_views.TITLES}
        self._debug_windows: dict[str, tuple[tk.Toplevel, ttk.Label]] = {}
        self._debug_photos = {}
        self._test_video: Path | None = None
        self._timeline_visible = False
        self._playback_config = None
        self._playback_pixel = None
        self._playback_label = None
        self._scrubbing = False
        self._pending_seek: float | None = None
        self._requested_paused: bool | None = None
        self.playback_position = tk.DoubleVar(value=0)
        self.playback_time = tk.StringVar(value="00:00 / --:--")
        device = source.strip()
        local_camera = re.fullmatch(r"\d{1,3}", device) is not None
        self.camera_input = tk.StringVar(value=LOCAL_INPUT if local_camera else IP_INPUT)
        self.camera_device = tk.StringVar(value=device if local_camera else "0")
        self.source = tk.StringVar(value="" if local_camera else source)
        self.username = tk.StringVar()
        self.password = tk.StringVar()
        self.rotation = tk.StringVar(value=rotation)
        self.mirror = tk.BooleanVar(value=mirror)
        self.outline = tk.BooleanVar(value=False)
        self.skeleton = tk.BooleanVar(value=False)
        self.detail = tk.BooleanVar(value=True)
        self.grid = tk.BooleanVar(value=True)
        self.smoothing = tk.BooleanVar(value=True)
        self.crop_demo = tk.BooleanVar(value=False)
        self.mode_label = tk.StringVar(value="DEMO / no camera access" if demo else "READY")
        self.message = tk.StringVar(value="Choose IP Webcam or laptop/USB camera, then Connect.")
        self.capture_info = tk.StringVar(value="Capture --   /   Inference --")
        self.frame_info = tk.StringVar(value="No input frames")
        self.body_info = tk.StringVar(value="Body: demonstration" if demo else "Body: waiting")
        self.face_info = tk.StringVar(value="Face: demonstration" if demo else "Face: waiting")
        self.pose_info = tk.StringVar(value="Pitch --   Yaw --   Roll --")
        self.meters = {
            name: tk.DoubleVar(value=0) for name in ("Left blink", "Right blink", "Mouth", "Smile")
        }
        self.ghost_camera = GhostCamera()
        self.ghost_enabled = tk.BooleanVar(value=False)
        self.ghost_fov = tk.DoubleVar(value=self.ghost_camera.fov_y)
        self.ghost_speed = tk.DoubleVar(value=self.ghost_camera.speed)
        self.ghost_info = tk.StringVar(value="Ghost camera off. The stage view is unchanged.")
        self._ghost_keys: set[str] = set()
        self._ghost_look = [0.0, 0.0]
        self._ghost_pointer: tuple[int, int] | None = None
        self._ghost_captured = False
        self._ghost_clock: float | None = None
        self._unity_bridge: StudioBridge | None = None
        self._unity_stopping = False
        self._unity_input_epoch = 0
        self._unity_face_barrier = None
        self._unity_face_defaults = FaceResponse().settings()
        self.unity_port = tk.StringVar(value="0" if godot_rig is not None else "39570")
        self.unity_info = tk.StringVar(value=f"OFF / no {self.engine} output.")
        self._configure()
        self._build()
        self.render_worker = GraphicsWorker(self.renderer)
        self.root.protocol("WM_DELETE_WINDOW", self.close)
        self.root.bind("<Escape>", self._escape)
        self.root.bind("<KeyPress>", self._ghost_key_press, add="+")
        self.root.bind("<KeyRelease>", self._ghost_key_release, add="+")
        self.preview.bind("<Button-1>", self._capture_pointer, add="+")
        self.preview.bind("<Motion>", self._ghost_motion, add="+")
        self._tick()
        self._render_tick()
        if avatar is not None:
            self.root.after(50, lambda: self.load_model(avatar, avatar_profile, avatar_mode))
        if source and not demo:
            self.root.after(100, self.connect)

    def _configure(self) -> None:
        self.root.title("TrickRoom | Motion Studio")
        screen_w, screen_h = self.root.winfo_screenwidth(), self.root.winfo_screenheight()
        width, height = min(1440, screen_w - 80), min(900, screen_h - 90)
        self.root.geometry(f"{width}x{height}+30+30")
        self.root.minsize(1020, 720)
        self.design = StudioTheme(self.root)

    def _fit_setup_layout(self) -> None:
        if not self.controls_canvas.winfo_ismapped():
            return
        minimum_width = 1020
        if hasattr(self, "settings_shell"):
            inspector_width = max(
                350,
                self.expand_sections_button.winfo_reqwidth()
                + self.collapse_sections_button.winfo_reqwidth()
                + 32,
                self.connect_button.winfo_reqwidth() + self.stop_button.winfo_reqwidth() + 64,
            )
            self.settings_shell.configure(width=inspector_width)
            self.workspace_title.configure(wraplength=inspector_width - 70)
            self.navigation_caption.configure(
                wraplength=max(135, self.navigation_panel.winfo_reqwidth() - 24)
            )
            minimum_width = min(
                self.root.winfo_screenwidth() - 80,
                max(
                    minimum_width,
                    self.heading_panel.winfo_reqwidth() + 32,
                    self.navigation_panel.winfo_reqwidth()
                    + inspector_width
                    + self.stage_heading.winfo_reqwidth()
                    + 80,
                ),
            )
            if minimum_width > self.root.winfo_width():
                self.root.geometry(f"{minimum_width}x{self.root.winfo_height()}")
        self.root.update_idletasks()
        canvas = self.controls_canvas
        chrome = self.root.winfo_height() - canvas.winfo_height()
        required = (
            self.connect_button.winfo_rooty()
            + self.connect_button.winfo_height()
            - canvas.winfo_rooty()
            + 8
        )
        local_required = required
        if self.camera_input.get() == IP_INPUT:
            local_required += (
                self.local_source_fields.winfo_reqheight() - self.ip_source_fields.winfo_height()
            )
        available = self.root.winfo_screenheight() - 90
        minimum = min(available, max(720, chrome + required, chrome + local_required))
        height = min(available, max(self.root.winfo_height(), chrome + required))
        self.root.minsize(minimum_width, minimum)
        self.root.geometry(f"{self.root.winfo_width()}x{height}")
        self._setup_layout_fitted = True

    def _build(self) -> None:
        shell = ttk.Frame(self.root, padding=16, style="App.TFrame")
        shell.pack(fill="both", expand=True)
        heading = ttk.Frame(shell, style="App.TFrame")
        self.heading_panel = heading
        heading.pack(fill="x", pady=(0, 18))
        self.brand_icon = ttk.Label(
            heading, style="App.TLabel", image=self.design.icon("brand", size=42)
        )
        self.brand_icon.pack(side="left", padx=(0, 12))
        brand = ttk.Frame(heading, style="App.TFrame")
        brand.pack(side="left")
        ttk.Label(brand, text="TrickRoom", style="Title.TLabel").pack(anchor="w")
        ttk.Label(
            brand,
            text="Godot motion capture" if self.godot_rig is not None else "Motion, made visible.",
            style="AppCaption.TLabel",
        ).pack(anchor="w")
        self.theme_buttons = {}
        for name in ("dark", "light"):
            button = ttk.Button(
                heading,
                text=THEME_NAMES[name],
                compound="left",
                style="Quiet.TButton",
                command=lambda name=name: self.set_theme(name),
            )
            button.pack(side="right", padx=(4, 0))
            self.theme_buttons[name] = button
        ttk.Button(heading, text="Disconnect", command=self.disconnect, style="Quiet.TButton").pack(
            side="right", padx=(8, 16)
        )
        self.mode_status = ttk.Label(heading, textvariable=self.mode_label, style="Badge.TLabel")
        self.mode_status.pack(side="right", padx=(8, 0))
        content = ttk.Frame(shell, style="App.TFrame")
        content.pack(fill="both", expand=True)
        content.columnconfigure(0, minsize=148)
        content.columnconfigure(1, weight=1)
        content.rowconfigure(0, weight=1)
        navigation = ttk.Frame(content, style="App.TFrame")
        self.navigation_panel = navigation
        navigation.grid(row=0, column=0, rowspan=2, sticky="nsew", padx=(0, 14))
        ttk.Label(navigation, text="WORKSPACE", style="AppCaption.TLabel").pack(
            anchor="w", padx=12, pady=(12, 12)
        )
        self.workspace_buttons = {}
        for name in WORKSPACES:
            button = ttk.Button(
                navigation,
                text=name,
                compound="left",
                style="Nav.TButton",
                command=lambda name=name: self.show_workspace(name),
            )
            button.pack(fill="x", pady=(0, 6))
            self.workspace_buttons[name] = button
        self.navigation_caption = ttk.Label(
            navigation,
            text="One source.\nYour whole performance.",
            style="AppMuted.TLabel",
            wraplength=135,
        )
        self.navigation_caption.pack(side="bottom", anchor="w", padx=12, pady=16)
        self.preview_frame = ttk.Frame(content, style="Card.TFrame", padding=10)
        self.preview_frame.grid(row=0, column=1, sticky="nsew", padx=(0, 14))
        stage_heading = ttk.Frame(self.preview_frame, padding=(6, 2, 6, 12))
        self.stage_heading = stage_heading
        stage_heading.pack(fill="x")
        ttk.Label(stage_heading, text="Studio preview", style="Section.TLabel").pack(side="left")
        ttk.Label(stage_heading, text="Synthetic only", style="Caption.TLabel").pack(side="right")
        telemetry = ttk.Frame(self.preview_frame, padding=(6, 10, 6, 0))
        telemetry.pack(side="bottom", fill="x")
        telemetry.columnconfigure(0, weight=1)
        self.body_summary = ttk.Label(
            telemetry, textvariable=self.body_info, style="Caption.TLabel"
        )
        self.face_summary = ttk.Label(
            telemetry, textvariable=self.face_info, style="Caption.TLabel"
        )
        self.body_summary.grid(row=0, column=0, sticky="ew")
        self.face_summary.grid(row=1, column=0, sticky="ew", pady=(2, 0))
        telemetry.bind(
            "<Configure>",
            lambda event: [
                label.configure(wraplength=max(160, event.width - 12))
                for label in (self.body_summary, self.face_summary)
            ],
        )
        self.preview = ttk.Label(self.preview_frame, background="#0a121c", anchor="center")
        self.preview.pack(fill="both", expand=True)
        self.playback_bar = ttk.Frame(content, padding=8, style="Card.TFrame")
        self.playback_bar.grid(row=1, column=1, sticky="ew", padx=(0, 14))
        self.playback_bar.columnconfigure(1, weight=1)
        self.playback_button = ttk.Button(
            self.playback_bar,
            text="Pause",
            width=8,
            command=self.toggle_playback,
            style="Quiet.TButton",
        )
        self.playback_button.grid(row=0, column=0, padx=(0, 8))
        self.playback_slider = ttk.Scale(
            self.playback_bar,
            from_=0,
            to=1,
            variable=self.playback_position,
            command=self._preview_seek,
            takefocus=True,
        )
        self.playback_slider.grid(row=0, column=1, sticky="ew")
        self.playback_slider.bind("<ButtonPress-1>", self._drag_playback)
        self.playback_slider.bind("<B1-Motion>", self._drag_playback)
        self.playback_slider.bind("<ButtonRelease-1>", self._commit_seek)
        for key in ("Left", "Right", "Home", "End"):
            self.playback_slider.bind(f"<KeyPress-{key}>", self._step_playback)
            self.playback_slider.bind(f"<KeyRelease-{key}>", self._commit_seek)
        self.playback_slider.bind("<FocusOut>", self._cancel_scrub)
        ttk.Label(
            self.playback_bar, textvariable=self.playback_time, style="Mono.TLabel", width=19
        ).grid(row=0, column=2, padx=(8, 0))
        self.playback_bar.grid_remove()
        side_shell = ttk.Frame(content, width=350, style="Card.TFrame", padding=14)
        self.settings_shell = side_shell
        side_shell.grid(row=0, column=2, rowspan=2, sticky="nsew")
        side_shell.pack_propagate(False)
        self.sections: dict[str, CollapsibleSection] = {}
        inspector_heading = ttk.Frame(side_shell)
        inspector_heading.pack(fill="x", pady=(2, 12))
        inspector_heading.columnconfigure(0, weight=1)
        self.workspace_title = ttk.Label(
            inspector_heading,
            text=WORKSPACE_TITLES["Start"],
            style="Page.TLabel",
            wraplength=270,
        )
        self.workspace_title.grid(row=0, column=0, sticky="w")
        self.find_button = ttk.Button(
            inspector_heading,
            text="Find settings",
            compound="image",
            style="Icon.TButton",
            command=self._focus_control_search,
        )
        self.find_button.grid(row=0, column=1, padx=(5, 0))
        self.find_panel = ttk.Frame(side_shell)
        search_heading = ttk.Frame(self.find_panel)
        search_heading.pack(fill="x", pady=(0, 5))
        self.search_icon = ttk.Label(search_heading, image=self.design.icon("search", size=15))
        self.search_icon.pack(side="left", padx=(0, 6))
        ttk.Label(search_heading, text="Find settings", style="Caption.TLabel").pack(side="left")
        ttk.Label(search_heading, text="Ctrl+F", style="Caption.TLabel").pack(side="right")
        self.control_query = tk.StringVar()
        self.control_search_info = tk.StringVar(
            value="Search names. Your credentials stay private."
        )
        self.control_search = ttk.Entry(self.find_panel, textvariable=self.control_query)
        self.control_search.pack(fill="x", pady=(3, 4))
        self.control_search.bind("<Down>", self._focus_control_results)
        self.control_search.bind("<Return>", self._activate_control)
        self.control_search.bind("<Escape>", self._close_control_search)
        self.control_result_frame = ttk.Frame(side_shell)
        self.control_results = tk.Listbox(
            self.control_result_frame,
            height=5,
            exportselection=False,
            highlightthickness=1,
            borderwidth=0,
            activestyle="dotbox",
            font=(self.design.family, 10),
        )
        result_scrollbar = ttk.Scrollbar(
            self.control_result_frame, command=self.control_results.yview
        )
        result_scrollbar.pack(side="right", fill="y")
        self.control_results.configure(yscrollcommand=result_scrollbar.set)
        self.control_results.pack(side="left", fill="both", expand=True)
        self.control_results.bind("<Return>", self._activate_control)
        self.control_results.bind("<Double-Button-1>", self._activate_control)
        self.control_results.bind("<Escape>", self._close_control_search)
        ttk.Label(
            self.find_panel,
            textvariable=self.control_search_info,
            style="Caption.TLabel",
            wraplength=320,
        ).pack(fill="x", pady=(0, 6))
        section_actions = ttk.Frame(side_shell)
        self.section_actions = section_actions
        section_actions.pack(fill="x", pady=(0, 6))
        self.expand_sections_button = ttk.Button(
            section_actions, text="Expand all", command=lambda: self.set_sections_expanded(True)
        )
        self.expand_sections_button.pack(side="left", fill="x", expand=True, padx=(0, 4))
        self.collapse_sections_button = ttk.Button(
            section_actions, text="Collapse all", command=lambda: self.set_sections_expanded(False)
        )
        self.collapse_sections_button.pack(side="left", fill="x", expand=True)
        self.workspace_notebook = ttk.Notebook(
            side_shell, takefocus=True, style="Workspace.TNotebook"
        )
        self.workspace_notebook.pack(fill="both", expand=True)
        self.workspace_panels: dict[str, ttk.Frame] = {}
        self.workspace_canvases: dict[str, tk.Canvas] = {}
        for name in WORKSPACES:
            page = ttk.Frame(self.workspace_notebook, padding=(0, 8, 0, 0))
            self.workspace_notebook.add(page, text=name, underline=0)
            scroll_shell = ttk.Frame(page)
            scroll_shell.pack(fill="both", expand=True)
            canvas = tk.Canvas(
                scroll_shell,
                width=310,
                background=self.design.palette.surface,
                highlightthickness=0,
                borderwidth=0,
            )
            scrollbar = ttk.Scrollbar(scroll_shell, orient="vertical", command=canvas.yview)
            canvas.configure(yscrollcommand=scrollbar.set)
            scrollbar.pack(side="right", fill="y")
            canvas.pack(side="left", fill="both", expand=True)
            page_panel = ttk.Frame(canvas)
            window = canvas.create_window((0, 0), window=page_panel, anchor="nw", width=310)
            canvas.bind(
                "<Configure>",
                lambda event, canvas=canvas, window=window: canvas.itemconfigure(
                    window, width=event.width
                ),
            )
            page_panel.bind(
                "<Configure>",
                lambda _event, canvas=canvas: canvas.configure(scrollregion=canvas.bbox("all")),
            )
            self.workspace_panels[name] = page_panel
            self.workspace_canvases[name] = canvas
        self.controls_canvas = self.workspace_canvases["Start"]
        self.workspace_notebook.enable_traversal()
        self.workspace_notebook.bind("<<NotebookTabChanged>>", self._workspace_changed)
        for number, name in enumerate(WORKSPACES, start=1):
            self.root.bind(
                f"<Control-Key-{number}>",
                lambda _event, name=name: self._workspace_shortcut(name),
            )
        for key in ("<Control-f>", "<Control-F>"):
            self.root.bind(key, self._focus_control_search)
        panel = self.workspace_panels["Start"]

        def section(text: str, *, expanded: bool = False) -> None:
            nonlocal panel
            group = CollapsibleSection(
                self.workspace_panels[SECTION_WORKSPACES[text]],
                "Godot connection"
                if text == "09 / UNITY OUTPUT" and self.godot_rig is not None
                else text,
                expanded=expanded or text in PRIMARY_SECTIONS,
                theme=self.design,
            )
            group.pack(fill="x", pady=(0, 6))
            self.sections[text] = group
            panel = group.body

        section("01 / INPUT", expanded=True)
        ttk.Label(panel, text="Camera source", style="Muted.TLabel").pack(anchor="w")
        self.camera_selector = ttk.Combobox(
            panel,
            textvariable=self.camera_input,
            state="readonly",
            values=(IP_INPUT, LOCAL_INPUT),
        )
        self.camera_selector.pack(fill="x", pady=(3, 5))
        self.camera_selector.bind("<<ComboboxSelected>>", self.select_camera_input)
        device_row = ttk.Frame(panel)
        self.local_source_fields = device_row
        ttk.Label(device_row, text="Device number", style="Muted.TLabel").pack(side="left")
        self.camera_device_entry = ttk.Spinbox(
            device_row, textvariable=self.camera_device, from_=0, to=999, width=5
        )
        self.camera_device_entry.pack(side="right")
        self.camera_device_entry.bind("<Return>", lambda _event: self.connect())
        ip_fields = ttk.Frame(panel)
        self.ip_source_fields = ip_fields
        ttk.Label(ip_fields, text="IP Webcam URL or video file", style="Muted.TLabel").pack(
            anchor="w",
        )
        self.source_entry = ttk.Entry(ip_fields, textvariable=self.source, show="*")
        self.source_entry.pack(fill="x", pady=5)
        self.source_entry.bind("<Return>", lambda _event: self.connect())
        show = tk.BooleanVar(value=False)
        self.reveal_source_button = ttk.Checkbutton(
            ip_fields,
            text="Reveal source",
            variable=show,
            command=lambda: self.source_entry.configure(
                show="" if show.get() else "*",
            ),
        )
        self.reveal_source_button.pack(anchor="w")
        controls = ttk.Frame(panel)
        self.input_processing_row = controls
        controls.pack(fill="x", pady=(8, 3))
        self.connect_button = ttk.Button(
            controls, text="Connect", command=self.connect, style="Accent.TButton"
        )
        self.connect_button.pack(side="left", fill="x", expand=True, padx=(0, 5))
        self.stop_button = ttk.Button(controls, text="Disconnect", command=self.disconnect)
        self.stop_button.pack(side="right", fill="x", expand=True)
        row = ttk.Frame(panel)
        row.pack(fill="x", pady=6)
        ttk.Label(row, text="Rotate input:").pack(side="left")
        ttk.Combobox(
            row,
            textvariable=self.rotation,
            state="readonly",
            width=9,
            values=("none", "left", "right", "180"),
        ).pack(side="right")
        ttk.Checkbutton(
            panel, text="Smooth motion (next connection)", variable=self.smoothing
        ).pack(anchor="w")
        self.auth_section = CollapsibleSection(panel, "Authentication", theme=self.design)
        self.auth_section.pack(fill="x", pady=(4, 8))
        auth = self.auth_section.body
        auth.columnconfigure((0, 1), weight=1)
        ttk.Label(auth, text="Username", style="Muted.TLabel").grid(row=0, column=0)
        ttk.Label(auth, text="Password", style="Muted.TLabel").grid(row=0, column=1)
        self.username_entry = ttk.Entry(auth, textvariable=self.username, width=14)
        self.username_entry.grid(row=1, column=0, sticky="ew", padx=(0, 6))
        self.password_entry = ttk.Entry(auth, textvariable=self.password, show="*", width=14)
        self.password_entry.grid(row=1, column=1, sticky="ew")
        self.demo_button = ttk.Button(panel, text="Run synthetic demo", command=self.start_demo)
        self.demo_button.pack(fill="x", pady=4)
        ttk.Checkbutton(panel, text="Demo: crop below knees", variable=self.crop_demo).pack(
            anchor="w"
        )
        self.video_button = ttk.Button(
            panel, text="Test from video...", command=self.choose_test_video
        )
        self.video_button.pack(fill="x", pady=(6, 3))
        self.replay_button = ttk.Button(
            panel, text="Replay last video", command=self.replay_test_video, state="disabled"
        )
        self.replay_button.pack(fill="x", pady=3)
        ttk.Label(
            panel,
            text="Video tests drive the synthetic avatar with real detections. "
            "Raw preview stays separately opt-in.",
            style="Muted.TLabel",
            wraplength=270,
        ).pack(fill="x", pady=(2, 4))
        self._camera_input_controls(True)
        section("02 / BLENDER MODEL")
        ttk.Label(panel, textvariable=self.model_info, wraplength=270, style="Muted.TLabel").pack(
            fill="x", pady=(0, 5)
        )
        self.load_model_button = ttk.Button(
            panel, text="Load Blender GLB...", command=self.choose_model
        )
        self.load_model_button.pack(fill="x", pady=3)
        ttk.Label(panel, text="Optional mapping profile (.json)", style="Muted.TLabel").pack(
            anchor="w"
        )
        ttk.Entry(panel, textvariable=self.model_profile).pack(fill="x", pady=3)
        ttk.Button(panel, text="Choose mapping profile...", command=self.choose_profile).pack(
            fill="x"
        )
        ttk.Label(panel, text="Animation mode", style="Muted.TLabel").pack(anchor="w")
        self.model_modes = ttk.Combobox(
            panel, textvariable=self.model_mode, state="readonly", values=("live", "bind")
        )
        self.model_modes.pack(fill="x", pady=(8, 3))
        self.model_modes.bind("<<ComboboxSelected>>", self.change_model_mode)
        model_actions = ttk.Frame(panel)
        model_actions.pack(fill="x")
        ttk.Button(model_actions, text="Recalibrate", command=self.recalibrate_model).pack(
            side="left", expand=True, fill="x", padx=(0, 4)
        )
        ttk.Button(model_actions, text="Use built-in", command=self.use_builtin).pack(
            side="left", expand=True, fill="x"
        )
        ttk.Button(panel, text="View model report", command=self.show_model_report).pack(
            fill="x", pady=3
        )
        section("03 / RIG MOTION")
        ttk.Checkbutton(panel, text="Enhanced motion (GLB only)", variable=self.rig_motion).pack(
            anchor="w"
        )
        ttk.Label(panel, text="Rig coordinates", style="Muted.TLabel").pack(anchor="w")
        ttk.Combobox(
            panel, textvariable=self.rig_space, state="readonly", values=("world", "image")
        ).pack(fill="x", pady=3)
        ttk.Checkbutton(
            panel, text="Constrain limb bend/twist", variable=self.rig_constraints
        ).pack(anchor="w")
        ttk.Checkbutton(
            panel, text="Relax lost limbs (not tracked)", variable=self.relax_missing
        ).pack(anchor="w")
        ttk.Label(panel, textvariable=self.motion_info, wraplength=270, style="Mono.TLabel").pack(
            fill="x", pady=5
        )
        section("04 / FACE RESPONSE")
        ttk.Checkbutton(panel, text="Shape facial response", variable=self.face_shaping).pack(
            anchor="w"
        )
        actions = ttk.Frame(panel)
        actions.pack(fill="x", pady=3)
        ttk.Button(
            actions, text="Neutral (1s)", command=lambda: self.calibrate_face("neutral")
        ).pack(side="left", fill="x", expand=True)
        ttk.Button(actions, text="Range (3s)", command=lambda: self.calibrate_face("range")).pack(
            side="left", fill="x", expand=True
        )
        ttk.Button(panel, text="Clear face calibration", command=self.clear_face_calibration).pack(
            fill="x", pady=3
        )
        labels = (
            "Left blink",
            "Right blink",
            "Jaw",
            "Smile",
            "Left brow",
            "Right brow",
            "Horizontal gaze",
            "Vertical gaze",
        )
        for name, label in zip(CHANNELS, labels, strict=True):
            self._slider_control(
                panel, f"{label} gain", self.face_gains[name], minimum=0.25, maximum=3
            )
        ttk.Label(
            panel, textvariable=self.face_response_info, wraplength=270, style="Muted.TLabel"
        ).pack(fill="x", pady=5)
        section("05 / PRESENTATION")
        for text, variable in (
            ("Mirror output (not inference)", self.mirror),
            ("Camera contour (debug)", self.outline),
            ("Skeleton joints (debug)", self.skeleton),
            ("Large head detail", self.detail),
            ("Perspective lab room", self.grid),
        ):
            ttk.Checkbutton(panel, text=text, variable=variable).pack(anchor="w")
        ttk.Button(panel, text="Open clean output window", command=self.open_output).pack(
            fill="x",
            pady=(8, 0),
        )
        section("06 / PRIVATE DEBUG WINDOWS")
        for name, label in (
            ("input", "Raw input camera (private)"),
            ("skeleton", "Detected skeleton on black"),
            ("face", "Detected face mesh on black"),
        ):
            ttk.Checkbutton(
                panel,
                text=label,
                variable=self.debug_options[name],
                command=lambda key=name: self.toggle_debug(key),
            ).pack(anchor="w")
        ttk.Label(
            panel,
            text="Raw input exposes the real feed in its own window. "
            "All debug views start off and never enter clean output.",
            style="Muted.TLabel",
            wraplength=270,
        ).pack(fill="x", pady=5)
        section("07 / TRACKING INPUT")
        for variable in (self.capture_info, self.frame_info, self.body_info, self.face_info):
            ttk.Label(panel, textvariable=variable, style="Mono.TLabel", wraplength=270).pack(
                anchor="w", pady=2
            )
        ttk.Label(panel, textvariable=self.pose_info, style="Mono.TLabel", wraplength=270).pack(
            anchor="w", pady=(4, 6)
        )
        for name, variable in self.meters.items():
            row = ttk.Frame(panel)
            row.pack(fill="x", pady=3)
            ttk.Label(row, text=name, width=11).pack(side="left")
            ttk.Progressbar(row, variable=variable, maximum=1, length=155).pack(side="right")
        ttk.Label(
            panel,
            text="Blink bars measure closure. Unavailable face resets the bars.",
            wraplength=270,
            style="Muted.TLabel",
        ).pack(fill="x", pady=6)

        section("08 / GHOST CAMERA")
        ttk.Checkbutton(
            panel,
            text="Fly the view (imported model only)",
            variable=self.ghost_enabled,
            command=self.toggle_ghost_camera,
        ).pack(anchor="w", pady=2)
        ttk.Label(
            panel,
            text=(
                "Click the stage to capture the mouse, then look with the mouse.\n"
                "W/A/S/D move, Q/E or Space/Ctrl rise and fall, Shift is precision.\n"
                "Esc releases the mouse. Tracking is unaffected by where you fly."
            ),
            wraplength=270,
            style="Muted.TLabel",
        ).pack(fill="x", pady=4)
        self._slider_control(
            panel,
            "Field of view",
            self.ghost_fov,
            minimum=MIN_FOV,
            maximum=MAX_FOV,
            digits=1,
            command=lambda _value: self.apply_ghost_fov(),
        )
        self._slider_control(panel, "Speed m/s", self.ghost_speed, minimum=0.5, maximum=8.0)
        ttk.Button(panel, text="Reset view", command=self.reset_ghost_camera).pack(
            fill="x", pady=(6, 2)
        )
        ttk.Label(panel, textvariable=self.ghost_info, style="Mono.TLabel", wraplength=270).pack(
            anchor="w", pady=4
        )
        ttk.Label(
            panel,
            text=(
                "The viewpoint is presentation only. It cannot improve a single-camera "
                "pose estimate, so steep angles expose depth error a front view hides."
            ),
            wraplength=270,
            style="Muted.TLabel",
        ).pack(fill="x", pady=4)

        section("09 / UNITY OUTPUT")
        port_row = ttk.Frame(panel)
        port_row.pack(fill="x", pady=3)
        ttk.Label(port_row, text="Loopback port").pack(side="left")
        self.unity_port_entry = ttk.Entry(port_row, textvariable=self.unity_port, width=9)
        self.unity_port_entry.pack(side="right")
        self.unity_button = ttk.Button(
            panel,
            text=f"Start {self.engine} output",
            command=self.toggle_unity,
            style="Accent.TButton",
        )
        self.unity_button.pack(fill="x", pady=4)
        ttk.Button(panel, text="Open tracking debug", command=self.open_tracking_debug).pack(
            fill="x", pady=3
        )
        ttk.Label(panel, textvariable=self.unity_info, wraplength=270, style="Mono.TLabel").pack(
            fill="x", pady=4
        )
        ttk.Label(
            panel,
            text="Film in the Godot stage window. The Studio preview is separate. "
            "Press 1 or 2 in Godot to cut, H to hide controls. Debug opens skeleton + face only."
            if self.godot_rig is not None
            else "Open TrickRoomDemo in Unity and press Play. This GUI owns the camera; "
            "do not also run a CLI producer. Unity uses the technical mannequin, not your "
            "Studio GLB. Debug opens skeleton + face; raw camera stays off.",
            wraplength=270,
            style="Muted.TLabel",
        ).pack(fill="x", pady=4)

        for name, (_description, titles) in WORKSPACES.items():
            for title in titles:
                self.sections[title].pack_forget()
                self.sections[title].pack(fill="x", pady=(0, 6))
                # Tk tab traversal follows sibling stacking order.
                self.sections[title].lift()
            self._bind_workspace_controls(self.workspace_panels[name])
        self._control_catalog = self._index_controls()
        self._control_matches: list[ControlLink] = []
        self.control_query.trace_add("write", self._refresh_control_results)
        self.privacy_info = tk.StringVar()
        self.debug_options["input"].trace_add("write", self._update_privacy_status)
        self._update_privacy_status()
        footer = ttk.Frame(shell, style="App.TFrame")
        footer.pack(side="bottom", fill="x", pady=(12, 0), before=content)
        self.status_message = ttk.Label(
            footer, textvariable=self.message, style="AppMuted.TLabel", wraplength=950
        )
        self.status_message.pack(fill="x", pady=(0, 7))
        self.status_message.bind(
            "<Configure>",
            lambda event: self.status_message.configure(wraplength=max(320, event.width)),
        )
        self.privacy_status = ttk.Label(
            footer,
            textvariable=self.privacy_info,
            style="AppCaption.TLabel",
            wraplength=950,
            compound="left",
        )
        self.privacy_status.pack(fill="x")
        self.privacy_status.bind(
            "<Configure>",
            lambda event: self.privacy_status.configure(wraplength=max(320, event.width - 30)),
        )
        ttk.Label(
            footer,
            text="Ctrl+1-5  workspace     Ctrl+F  find     Esc  release / disconnect",
            style="AppCaption.TLabel",
        ).pack(anchor="e")
        self.set_theme("light")

    def set_theme(self, name: str) -> None:
        self.design.apply(name)
        p = self.design.palette
        self.brand_icon.configure(image=self.design.icon("brand", size=42))
        self.search_icon.configure(image=self.design.icon("search", size=15))
        self.find_button.configure(image=self.design.icon("search", size=16))
        for choice, button in self.theme_buttons.items():
            button.configure(
                image=self.design.icon("sun" if choice == "light" else "moon", size=17),
                style="SelectedTheme.TButton" if name == choice else "Quiet.TButton",
            )
        for canvas in self.workspace_canvases.values():
            canvas.configure(background=p.surface)
        for section in self.sections.values():
            section.refresh_theme()
        self.auth_section.refresh_theme()
        self.control_results.configure(
            background=p.subtle,
            foreground=p.text,
            selectbackground=p.accent_soft,
            selectforeground=p.text,
            highlightbackground=p.border,
            highlightcolor=p.accent,
        )
        self._refresh_workspace_navigation(self.workspace_notebook.tab("current", "text"))
        self._update_privacy_status()

    def _refresh_workspace_navigation(self, name: str) -> None:
        for workspace, button in getattr(self, "workspace_buttons", {}).items():
            button.configure(
                image=self.design.icon(workspace, selected=workspace == name),
                style="SelectedNav.TButton" if workspace == name else "Nav.TButton",
            )
        if hasattr(self, "workspace_title"):
            self.workspace_title.configure(text=WORKSPACE_TITLES[name])

    def _numeric_readout(self, parent, variable: tk.DoubleVar, *, digits: int = 2) -> ttk.Label:
        text = tk.StringVar()

        def refresh(*_args):
            text.set(f"{variable.get():.{digits}f}")

        variable.trace_add("write", refresh)
        refresh()
        return ttk.Label(parent, textvariable=text, width=5, style="Mono.TLabel")

    def _slider_control(
        self,
        parent: ttk.Frame,
        text: str,
        variable: tk.DoubleVar,
        *,
        minimum: float,
        maximum: float,
        digits: int = 2,
        command: Callable[[str], None] | None = None,
    ) -> None:
        row = ttk.Frame(parent)
        row.pack(fill="x", pady=(2, 6))
        row.columnconfigure(0, weight=1)
        ttk.Label(row, text=text, wraplength=210).grid(row=0, column=0, sticky="w")
        self._numeric_readout(row, variable, digits=digits).grid(row=0, column=1, sticky="e")
        ttk.Scale(row, from_=minimum, to=maximum, variable=variable, command=command).grid(
            row=1, column=0, columnspan=2, sticky="ew", pady=(2, 0)
        )

    def _workspace_changed(self, _event=None) -> None:
        name = self.workspace_notebook.tab("current", "text")
        self.controls_canvas = self.workspace_canvases[name]
        self._refresh_workspace_navigation(name)
        self.release_pointer()

    def show_workspace(self, name: str) -> None:
        self.workspace_notebook.select(tuple(WORKSPACES).index(name))
        self._workspace_changed()

    def _workspace_shortcut(self, name: str) -> str:
        self.show_workspace(name)
        self.workspace_notebook.focus_set()
        return "break"

    def _bind_workspace_controls(self, widget: tk.Widget) -> None:
        widget.bind("<MouseWheel>", self._scroll_controls, add="+")
        if isinstance(
            widget,
            ttk.Entry | ttk.Combobox | ttk.Spinbox | ttk.Scale | ttk.Button | ttk.Checkbutton,
        ):
            widget.bind(
                "<FocusIn>",
                lambda _event, widget=widget: self.root.after_idle(
                    lambda: self._ensure_control_visible(widget)
                ),
                add="+",
            )
        for child in widget.winfo_children():
            self._bind_workspace_controls(child)

    def _scroll_controls(self, event) -> str:
        if event.delta:
            self.controls_canvas.yview_scroll(-int(math.copysign(1, event.delta)) * 3, "units")
        return "break"

    def _ensure_control_visible(self, widget: tk.Widget) -> None:
        if not widget.winfo_exists() or not widget.winfo_ismapped():
            return
        name = self.workspace_notebook.tab("current", "text")
        panel = self.workspace_panels[name]
        canvas = self.workspace_canvases[name]
        ancestor, top = widget, 0
        while ancestor is not panel:
            top += ancestor.winfo_y()
            ancestor = ancestor.master
            if ancestor is None:
                return
        bounds = canvas.bbox("all")
        if bounds is None:
            return
        total = max(1, bounds[3])
        visible_top = canvas.yview()[0] * total
        bottom = top + widget.winfo_height()
        if top < visible_top:
            canvas.yview_moveto(max(0, top - 8) / total)
        elif bottom > visible_top + canvas.winfo_height():
            canvas.yview_moveto((bottom + 8 - canvas.winfo_height()) / total)

    def _index_controls(self) -> tuple[ControlLink, ...]:
        controls = []

        def collect(widget: tk.Widget, section: str):
            if isinstance(widget, ttk.Label | ttk.Button | ttk.Checkbutton):
                # A textvariable may resolve to a private value; never read its text.
                dynamic = "textvariable" in widget.keys() and widget.cget("textvariable")
                if not dynamic:
                    label = str(widget.cget("text")).strip()
                    if label and len(label) <= 64 and "\n" not in label:
                        controls.append(
                            ControlLink(section, label, widget, CONTROL_ALIASES.get(label, ""))
                        )
            for child in widget.winfo_children():
                collect(child, section)

        for title, section in self.sections.items():
            label = title.split(" / ", 1)[1].replace("UNITY", self.engine.upper())
            controls.append(ControlLink(title, label, section.header))
            collect(section.body, title)
        return tuple(controls)

    def _refresh_control_results(self, *_args) -> None:
        query = self.control_query.get()
        self._control_matches = matching_controls(self._control_catalog, query)
        self.control_results.delete(0, "end")
        for control in self._control_matches:
            self.control_results.insert(
                "end", f"{SECTION_WORKSPACES[control.section]} / {control.label}"
            )
        if query.strip():
            self.find_panel.pack(fill="x", before=self.section_actions)
            self.control_result_frame.pack(fill="x", pady=(0, 5), before=self.section_actions)
            if self._control_matches:
                self.control_results.selection_set(0)
            self.control_search_info.set(
                f"{len(self._control_matches)} matches. Enter jumps; it never runs an action."
                if self._control_matches
                else "No matching control. Try camera, Unity, jaw or debug."
            )
        else:
            self.control_result_frame.pack_forget()
            self.control_search_info.set("Search labels, never source or auth values.")

    def _focus_control_search(self, _event=None) -> str:
        self.find_panel.pack(fill="x", before=self.section_actions)
        self.root.update_idletasks()
        self.release_pointer()
        self.control_search.focus_set()
        self.control_search.selection_range(0, "end")
        return "break"

    def _focus_control_results(self, _event=None) -> str:
        if self._control_matches:
            self.control_results.focus_set()
        return "break"

    def _close_control_search(self, _event=None) -> str:
        self.control_query.set("")
        self.control_search.focus_set()
        return "break"

    def _activate_control(self, _event=None) -> str:
        selected = self.control_results.curselection()
        if selected and self._control_matches:
            self.reveal_control(self._control_matches[selected[0]])
        return "break"

    def reveal_control(self, control: ControlLink) -> None:
        self.control_query.set("")
        finder = getattr(self, "find_panel", None)
        if finder is not None:
            finder.pack_forget()
        self.show_workspace(SECTION_WORKSPACES[control.section])
        section = self.sections[control.section]
        section.set_expanded(True)
        auth = getattr(self, "auth_section", None)
        if (
            auth is not None
            and self.camera_input.get() == IP_INPUT
            and str(control.widget).startswith(str(auth) + ".")
        ):
            auth.set_expanded(True)
        self.root.update_idletasks()
        widget = control.widget
        if not widget.winfo_ismapped():
            if finder is not None:
                finder.pack(fill="x", before=self.section_actions)
            section.header.focus_set()
            self.control_search_info.set(
                "IP fields are hidden for laptop input. Choose IP Webcam on Start "
                "(disconnect first if active)."
            )
            return
        self._ensure_control_visible(widget)
        target = widget
        if isinstance(widget, ttk.Label):
            siblings = widget.master.winfo_children()
            following = siblings[siblings.index(widget) + 1 :]
            if widget.winfo_manager() == "grid":
                column = widget.grid_info()["column"]
                following = [
                    sibling
                    for sibling in following
                    if sibling.winfo_manager() == "grid" and sibling.grid_info()["column"] == column
                ]
            target = next(
                (
                    sibling
                    for sibling in following
                    if isinstance(sibling, ttk.Entry | ttk.Combobox | ttk.Spinbox | ttk.Scale)
                ),
                section.header,
            )
        if isinstance(target, ttk.Widget) and target.instate(["disabled"]):
            if finder is not None:
                finder.pack(fill="x", before=self.section_actions)
            target = section.header
            self.control_search_info.set("Control found; locked while its operation is active.")
        target.focus_set()

    def _update_privacy_status(self, *_args) -> None:
        self.privacy_info.set(
            "RAW DEBUG ON  /  Private camera window is visible."
            if self.debug_options["input"].get()
            else "RAW CAMERA DEBUG OFF  /  Camera pixels never enter outputs."
        )
        if hasattr(self, "privacy_status"):
            self.privacy_status.configure(
                style="Warning.TLabel"
                if self.debug_options["input"].get()
                else "AppCaption.TLabel",
                image=self.design.icon("shield", size=16),
            )

    # --- ghost camera -----------------------------------------------------
    # Input is collected here and handed to the camera as an abstract command.
    # Keeping device handling outside the camera means a focused control simply
    # stops producing movement instead of fighting it.

    MOVE_KEYS = {
        "w": "forward",
        "s": "back",
        "a": "left",
        "d": "right",
        "e": "up",
        "q": "down",
        "space": "up",
        "control_l": "down",
        "control_r": "down",
        "shift_l": "slow",
        "shift_r": "slow",
    }

    def _escape(self, _event=None) -> None:
        """Escape releases the pointer first, and only then disconnects."""
        if self._ghost_captured:
            self.release_pointer()
            return
        self.disconnect()

    def _ghost_active(self) -> bool:
        enabled = getattr(self, "ghost_enabled", None)
        return bool(enabled.get()) if enabled is not None else False

    def _ghost_key_press(self, event) -> None:
        if not self._ghost_active():
            return
        key = (event.keysym or "").lower()
        if key in self.MOVE_KEYS and not isinstance(
            self.root.focus_get(),
            ttk.Entry
            | tk.Entry
            | ttk.Scale
            | ttk.Spinbox
            | ttk.Combobox
            | ttk.Notebook
            | tk.Listbox
            | ttk.Button
            | ttk.Checkbutton,
        ):
            self._ghost_keys.add(key)

    def _ghost_key_release(self, event) -> None:
        self._ghost_keys.discard((event.keysym or "").lower())

    def _stage_centre(self) -> tuple[int, int] | None:
        """Middle of the stage label, used as the anchor the pointer returns to."""
        widget = getattr(self, "preview", None)
        if widget is None or not widget.winfo_exists():
            return None
        width, height = widget.winfo_width(), widget.winfo_height()
        if width < 16 or height < 16:
            return None
        return width // 2, height // 2

    def _capture_pointer(self, _event=None) -> None:
        if not self._ghost_active():
            return
        self._ghost_captured = True
        self._ghost_pointer = None
        try:
            self.preview.focus_set()
            self.preview.configure(cursor="none")
            self.preview_frame.configure(cursor="none")
        except tk.TclError:
            pass
        self._recentre_pointer()
        self.ghost_info.set("MOUSE CAPTURED / Esc releases")

    def _recentre_pointer(self) -> None:
        """Put the pointer back in the middle so turning is never cut short.

        Without this the cursor reaches the edge of the stage, motion events
        stop and the camera stops turning part way round. Warping back each
        time keeps yaw genuinely unlimited.
        """
        centre = self._stage_centre()
        if centre is None or not self._ghost_captured:
            return
        try:
            self.preview.event_generate("<Motion>", warp=True, x=centre[0], y=centre[1])
        except tk.TclError:
            pass

    def release_pointer(self) -> None:
        self._ghost_captured = False
        self._ghost_pointer = None
        self._ghost_keys.clear()
        self._ghost_look = [0.0, 0.0]
        for name in ("preview", "preview_frame"):
            widget = getattr(self, name, None)
            if widget is None:
                continue
            try:
                widget.configure(cursor="")
            except tk.TclError:
                pass

    def _ghost_motion(self, event) -> None:
        if not (self._ghost_active() and self._ghost_captured):
            return
        centre = self._stage_centre()
        if centre is None:
            # No usable stage to anchor to; fall back to plain deltas.
            if self._ghost_pointer is not None:
                self._ghost_look[0] += event.x - self._ghost_pointer[0]
                self._ghost_look[1] += event.y - self._ghost_pointer[1]
            self._ghost_pointer = (event.x, event.y)
            return
        if (event.x, event.y) == centre:
            return  # our own warp coming back, not the user moving
        self._ghost_look[0] += event.x - centre[0]
        self._ghost_look[1] += event.y - centre[1]
        self._recentre_pointer()

    def toggle_ghost_camera(self) -> None:
        if not self._ghost_active():
            self.release_pointer()
            self.ghost_info.set("Ghost camera off. The stage view is unchanged.")
            return
        self.ghost_info.set("Click the stage to capture the mouse.")

    def apply_ghost_fov(self) -> None:
        try:
            self.ghost_camera.set_fov(float(self.ghost_fov.get()))
        except ValueError:
            pass

    def reset_ghost_camera(self) -> None:
        self.ghost_camera.reset()
        self.ghost_fov.set(self.ghost_camera.fov_y)
        self.release_pointer()

    def _advance_ghost_camera(self, now: float) -> None:
        # Harnesses build a Studio with only the fields a test needs, so this
        # step must be inert rather than raising when the camera is absent.
        if getattr(self, "ghost_camera", None) is None:
            return
        previous = getattr(self, "_ghost_clock", None)
        self._ghost_clock = now
        if not self._ghost_active():
            return
        held = self._ghost_keys
        command = CameraCommand(
            forward=("w" in held) - ("s" in held),
            side=("d" in held) - ("a" in held),
            up=(("e" in held) or ("space" in held)) - (("q" in held) or ("control_l" in held)),
            yaw_delta=self._ghost_look[0],
            pitch_delta=self._ghost_look[1],
            slow=("shift_l" in held) or ("shift_r" in held),
        )
        self._ghost_look = [0.0, 0.0]
        speed = float(self.ghost_speed.get())
        if speed > 0:
            self.ghost_camera.speed = speed
        self.ghost_camera.update(command, now - previous if previous is not None else 0.0)
        pose = self.ghost_camera.pose()
        x, y, z = pose["position"]
        self.ghost_info.set(
            f"x {x:+.2f}  y {y:+.2f}  z {z:+.2f}\n"
            f"yaw {pose['yaw']:+.1f}  pitch {pose['pitch']:+.1f}  fov {pose['fov']:.0f}\n"
            + ("MOUSE CAPTURED / Esc releases" if self._ghost_captured else "Click stage for mouse")
        )

    def set_sections_expanded(self, expanded: bool) -> None:
        for section in self.sections.values():
            section.set_expanded(expanded)
        if hasattr(self, "auth_section"):
            self.auth_section.set_expanded(expanded)
        if not expanded:
            canvases = getattr(self, "workspace_canvases", {"current": self.controls_canvas})
            for canvas in canvases.values():
                canvas.yview_moveto(0)

    def choose_profile(self) -> None:
        path = filedialog.askopenfilename(
            parent=self.root,
            title="Select TrickRoom mapping profile",
            filetypes=(("JSON mapping", "*.json"),),
        )
        if path:
            self.model_profile.set(path)

    def choose_model(self) -> None:
        path = filedialog.askopenfilename(
            parent=self.root,
            title="Import Blender-exported GLB",
            filetypes=(("glTF binary model", "*.glb"),),
        )
        if path:
            profile = Path(self.model_profile.get()) if self.model_profile.get().strip() else None
            self.load_model(Path(path), profile)

    def load_model(self, path: Path, profile: Path | None = None, mode: str = "live") -> None:
        if self._closing or self._model_pending:
            return
        self.load_model_button.configure(state="disabled")
        self._model_pending = True
        self._model_generation += 1
        generation = self._model_generation
        self.model_info.set("Validating model... current avatar remains available.")

        def worker():
            try:
                sidecar = path.with_suffix(".trickroom.json")
                selected = profile or (sidecar if sidecar.is_file() else None)
                asset = load_asset(path, selected)
                instance = AvatarInstance(asset)
                instance.set_mode(mode, time.perf_counter())
                self._model_results.put((generation, instance, asset.report(), None))
            except (AssetError, OSError) as error:
                self._model_results.put((generation, None, None, str(error)))

        self._model_thread = threading.Thread(
            target=worker, name="trickroom-model-loader", daemon=True
        )
        self._model_thread.start()

    def _poll_model(self) -> None:
        if self._model_commit is not None:
            future, instance, report = self._model_commit
            if not future.done():
                return
            future.result()
            self._model_commit = None
            self._finish_model(instance, report)
            return
        try:
            generation, instance, report, error = self._model_results.get_nowait()
        except queue.Empty:
            if (
                self._model_pending
                and self._model_thread is not None
                and not self._model_thread.is_alive()
            ):
                self._model_pending = False
                self.load_model_button.configure(state="normal")
                self.model_info.set(
                    "Loader ended unexpectedly; previous avatar retained. See terminal."
                )
            return
        if generation != self._model_generation or self._closing:
            self._model_pending = False
            return
        if error:
            self._model_pending = False
            self.load_model_button.configure(state="normal")
            self.model_info.set("Import rejected: " + error)
            return
        future = self._render_command(lambda: self.renderer.set_model(instance))
        self._model_commit = (future, instance, report)

    def _finish_model(self, instance: AvatarInstance, report: dict) -> None:
        self._model_pending = False
        self.load_model_button.configure(state="normal")
        self._model_report = report
        self.model_mode.set(instance.mode)
        self.model_modes.configure(values=("live", "bind", *(c.name for c in instance.asset.clips)))
        warning = (
            f"\n{len(report['warnings'])} warning(s); view report." if report["warnings"] else ""
        )
        self.model_info.set(
            f"{report['name']}\n{report['triangles']} triangles / "
            f"{len(report['bones'])} mapped bones"
            f"\n{len(report['shapes'])} shape keys / {len(report['clips'])} clips{warning}"
        )

    def use_builtin(self) -> None:
        if self._model_pending:
            self.model_info.set("Wait for model validation to finish before switching.")
            return
        self._render_command(self.renderer.use_builtin)
        self._model_generation += 1
        self._model_pending = False
        self.load_model_button.configure(state="normal")
        self._model_report = None
        self.model_mode.set("live")
        self.model_modes.configure(values=("live", "bind"))
        self.model_info.set("Built-in reference character")

    def change_model_mode(self, _event=None) -> None:
        if self._model_pending:
            return
        if self._model_report is None:
            self.model_mode.set("live")
            self.model_info.set("Load a GLB to use bind-pose or clip previews.")
            return
        mode, now = self.model_mode.get(), time.perf_counter()
        self._render_command(lambda: self.renderer.imported.set_mode(mode, now))

    def recalibrate_model(self) -> None:
        if self._model_report is not None and not self._model_pending:
            self._render_command(lambda: self.renderer.imported.reset_calibration())
            self.message.set("Scale smoothing reset. Model size follows the current pose framing.")

    def calibrate_face(self, kind: str) -> None:
        state = self.runtime.observation if self.runtime is not None else None
        now = time.perf_counter()
        if (
            self.demo
            or state is None
            or state.face is None
            or state.age(now) > 0.6
            or self.runtime.status.state == "PAUSED"
        ):
            self.message.set("Face calibration requires a fresh camera/replay detection, not demo.")
            return
        if kind == "range" and not self.render_worker.status.face_calibrated:
            self.message.set("Calibrate a neutral face before capturing expression range.")
            return
        if kind not in ("neutral", "range"):
            self.message.set("Choose neutral or range face calibration.")
            return
        self._render_command(lambda: self.renderer.face_response.begin(kind, now))
        self.face_shaping.set(True)
        self.message.set("Starting session-only face calibration...")

    def clear_face_calibration(self) -> None:
        def clear():
            self.renderer.face_response.reset()
            self.renderer.face_response.enabled = False

        self._render_command(clear)
        self.face_shaping.set(False)
        self.message.set("Face calibration cleared; no personal values were saved.")

    def show_model_report(self) -> None:
        if self._model_report is None:
            self.model_info.set("Load a prepared GLB to inspect its bone, shape and clip report.")
            return
        window = tk.Toplevel(self.root)
        window.title("TrickRoom - Imported model report")
        text = ScrolledText(
            window,
            width=86,
            height=30,
            background=self.design.palette.surface,
            foreground=self.design.palette.text,
            insertbackground=self.design.palette.text,
            font=("Cascadia Mono", 10),
        )
        text.pack(fill="both", expand=True)
        text.insert("1.0", json.dumps(self._model_report, indent=2))
        text.configure(state="disabled")

    def _can_change_source(self) -> bool:
        if self._closing:
            return False
        if self._disconnecting or (self.runtime is not None and self.runtime.alive):
            self.message.set("Disconnect and wait for shutdown before changing the source.")
            return False
        return True

    def _camera_input_controls(self, idle: bool) -> None:
        local = self.camera_input.get() == LOCAL_INPUT
        if hasattr(self, "local_source_fields"):
            hidden = self.ip_source_fields if local else self.local_source_fields
            visible = self.local_source_fields if local else self.ip_source_fields
            hidden.pack_forget()
            visible.pack(fill="x", pady=(3, 5), before=self.input_processing_row)
        if hasattr(self, "auth_section"):
            if local:
                self.auth_section.pack_forget()
            else:
                self.auth_section.pack(fill="x", pady=(4, 8), before=self.demo_button)
        self.camera_selector.configure(state="readonly" if idle else "disabled")
        self.camera_device_entry.configure(state="normal" if idle and local else "disabled")
        for widget in (
            self.source_entry,
            self.reveal_source_button,
            self.username_entry,
            self.password_entry,
        ):
            widget.configure(state="normal" if idle and not local else "disabled")

    def select_camera_input(self, _event=None) -> None:
        idle = self._can_change_source()
        self._camera_input_controls(idle)
        if idle:
            self.message.set(
                "Local camera selected. Device 0 is usually built-in; choose another number "
                "for a USB camera. Press Connect to open it."
                if self.camera_input.get() == LOCAL_INPUT
                else "Paste the IP Webcam video URL or choose a recording, then Connect."
            )

    def choose_test_video(self) -> None:
        if not self._can_change_source():
            return
        path = filedialog.askopenfilename(
            parent=self.root,
            title="Choose a recording for the synthetic test view",
            filetypes=(
                ("Video recordings", "*.mp4 *.avi *.mov *.mkv *.webm *.m4v"),
                ("All files", "*.*"),
            ),
        )
        if path:
            self.play_test_video(Path(path))

    def play_test_video(self, path: Path) -> None:
        if not self._can_change_source():
            return
        if self._model_pending:
            self.message.set("Wait for model loading to finish before starting a video test.")
            return
        try:
            source = Source.parse(str(path))
            if source.kind != "file":
                raise ValueError("Choose an existing video file, not a camera or network source.")
        except (ValueError, OSError):
            self.message.set("Video test could not start. Choose an existing readable video file.")
            return
        self.source.set(str(source.location))
        if self._model_report is not None:
            self.model_mode.set("live")
            now = time.perf_counter()
            self._render_command(lambda: self.renderer.imported.set_mode("live", now))
        self._start_source(source)

    def replay_test_video(self) -> None:
        if self._test_video is None:
            self.message.set("Choose a recording with Test from video first.")
            return
        self.play_test_video(self._test_video)

    def connect(self) -> None:
        if not self._can_change_source():
            return
        try:
            if self.camera_input.get() == LOCAL_INPUT:
                try:
                    source = Source.parse(self.camera_device.get())
                except ValueError as error:
                    raise ValueError("Use a local camera device number from 0 to 999.") from error
                if source.kind != "device":
                    raise ValueError("Use a local camera device number from 0 to 999.")
            elif self.camera_input.get() == IP_INPUT:
                source = Source.parse(self.source.get(), self.username.get(), self.password.get())
            else:
                raise ValueError("Choose IP Webcam / video file or Laptop / USB camera.")
        except ValueError as error:
            self.message.set(str(error))
            return
        self._start_source(source)

    def _start_source(
        self,
        source: Source,
        *,
        start_position: float = 0.0,
        paused: bool = False,
        preserve_face_calibration: bool = False,
    ) -> None:
        if source.kind == "file":
            self._test_video = Path(source.location)
        if hasattr(self, "camera_input"):
            self.camera_input.set(LOCAL_INPUT if source.kind == "device" else IP_INPUT)
            if source.kind == "device":
                self.camera_device.set(str(source.location))
        if preserve_face_calibration:
            self._reset_seek_presentation()
        else:
            self._unity_face_barrier = self._render_command(self.renderer.reset_motion)
        self._scrubbing = False
        self._pending_seek = None
        self._requested_paused = paused
        self.demo = False
        self._unity_input_epoch = getattr(self, "_unity_input_epoch", 0) + 1
        self.runtime = Runtime(
            source,
            self.models,
            self.rotation.get(),
            self.tracking_size,
            self.smoothing.get(),
            start_position=start_position,
            paused=paused,
        )
        self.runtime.enable_input_preview(self.debug_options["input"].get())
        try:
            self.runtime.start()
        except (OSError, RuntimeError):
            self.mode_label.set("ERROR / SYNTHETIC OUTPUT ONLY")
            self.message.set(self.runtime.status.message)
            self._connection_buttons(True)
            return
        self.mode_label.set(
            "VIDEO REPLAY / LOADING" if source.kind == "file" else "LIVE INPUT / LOADING"
        )
        self.message.set(
            "Loading video test. No live camera is opened; output stays synthetic."
            if source.kind == "file"
            else "Loading local models. Camera pixels remain private."
        )
        self._connection_buttons(False)

    def _reset_seek_presentation(self) -> None:
        self._render_command(lambda: self.renderer.reset_motion(preserve_face_calibration=True))
        self._debug_photos.clear()
        for _window, label in self._debug_windows.values():
            label.configure(image="")

    def _playback_available(self) -> bool:
        return (
            self.runtime is not None
            and self.runtime.camera.source.kind == "file"
            and not self._closing
            and not self._disconnecting
            and self.runtime.status.state in ("RUNNING", "PAUSED", "ENDED")
            and (self.runtime.status.state != "ENDED" or not self.runtime.alive)
        )

    def toggle_playback(self) -> None:
        if not self._playback_available():
            return
        if self.runtime.status.state == "ENDED":
            self._start_source(self.runtime.camera.source, preserve_face_calibration=True)
            return
        try:
            paused = (
                self._requested_paused
                if self._requested_paused is not None
                else self.runtime.camera.status.paused
            )
            self.runtime.set_paused(not paused)
            self._requested_paused = not paused
            if not paused:
                self._render_command(self._pause_face_calibration)
        except (ValueError, RuntimeError) as error:
            self.message.set(str(error))

    def seek_playback(self, seconds: float) -> None:
        if not self._playback_available():
            return
        capture = self.runtime.camera.status
        if (
            not math.isfinite(seconds)
            or capture.duration_seconds <= 0
            or not 0 <= seconds <= capture.duration_seconds
        ):
            self.message.set("Select a position inside the recording timeline.")
            return
        try:
            if self.runtime.status.state == "ENDED":
                self._start_source(
                    self.runtime.camera.source,
                    start_position=seconds,
                    preserve_face_calibration=True,
                )
            else:
                self.runtime.seek(seconds)
                self._pending_seek = seconds
                self._reset_seek_presentation()
        except (ValueError, RuntimeError) as error:
            self.message.set(str(error))

    def _preview_seek(self, _value=None) -> None:
        if self._scrubbing and self.runtime is not None:
            label = (
                f"{format_replay_time(self.playback_position.get())} / "
                f"{format_replay_time(self.runtime.camera.status.duration_seconds)}"
            )
            if self.playback_time.get() != label:
                self.playback_time.set(label)

    def _drag_playback(self, event) -> str:
        if not self.playback_slider.instate(["disabled"]):
            if not self._scrubbing:
                self.playback_slider.focus_set()
            self._scrubbing = True
            self.playback_position.set(float(self.playback_slider.get(event.x, event.y)))
            self._preview_seek()
        return "break"

    def _commit_seek(self, _event=None) -> str:
        scrubbing = self._scrubbing
        self._scrubbing = False
        if scrubbing and not self.playback_slider.instate(["disabled"]):
            self.seek_playback(self.playback_position.get())
        return "break"

    def _step_playback(self, event) -> str:
        if not self.playback_slider.instate(["disabled"]):
            duration = self.runtime.camera.status.duration_seconds
            position = self.playback_position.get()
            targets = {"Left": position - 1, "Right": position + 1, "Home": 0.0, "End": duration}
            self._scrubbing = True
            self.playback_position.set(max(0.0, min(duration, targets[event.keysym])))
            self._preview_seek()
        return "break"

    def _cancel_scrub(self, _event=None) -> None:
        self._scrubbing = False

    def _update_playback(self) -> None:
        visible = (
            self.runtime is not None
            and self.runtime.camera.source.kind == "file"
            and not self._disconnecting
            and not self.demo
        )
        if visible != self._timeline_visible:
            self._timeline_visible = visible
            if visible:
                self.playback_bar.grid()
            else:
                self.playback_bar.grid_remove()
                self._scrubbing = False
        if not visible:
            self._pending_seek = self._requested_paused = None
            self._playback_config = None
            self._playback_pixel = None
            self._playback_label = None
            return
        capture, status = self.runtime.camera.status, self.runtime.status
        if self._pending_seek is not None:
            if status.state == "ENDED" and not self.runtime.alive:
                self._start_source(
                    self.runtime.camera.source,
                    start_position=self._pending_seek,
                    paused=(
                        self._requested_paused
                        if self._requested_paused is not None
                        else capture.paused
                    ),
                    preserve_face_calibration=True,
                )
                return
            if self.runtime.observation is not None or status.state in ("ERROR", "STOPPED"):
                self._pending_seek = None
        if self._requested_paused == capture.paused:
            self._requested_paused = None
        paused = self._requested_paused if self._requested_paused is not None else capture.paused
        available = self._playback_available()
        duration = capture.duration_seconds
        config = ("Play" if paused or status.state == "ENDED" else "Pause", available, duration)
        if config != self._playback_config:
            self.playback_button.configure(
                text=config[0], state="normal" if available else "disabled"
            )
            self.playback_slider.configure(to=duration if duration > 0 else 1)
            self.playback_slider.state(
                ["!disabled"] if available and duration > 0 else ["disabled"]
            )
            self._playback_config = config
        if not self._scrubbing:
            state = self.runtime.observation
            position = (
                state.media_time
                if state is not None
                and state.media_time is not None
                and capture.state != "SEEKING"
                and status.state != "ENDED"
                else capture.position_seconds
            )
            position = min(position, duration) if duration > 0 else 0
            # The thumb only moves a few pixels a second, but this runs every
            # tick. Writing the variable each time redraws the scale about
            # sixty times a second for no visible change, which shows up as
            # shimmer while the avatar is competing for the UI thread. Quantise
            # to the thumb's own pixel resolution and only write when it would
            # actually land somewhere new.
            width = self.playback_slider.winfo_width()
            if not isinstance(width, int) or width <= 1 or duration <= 0:
                # Width unknown, so the thumb cannot be quantised. Fall back to
                # updating every tick rather than guessing a resolution.
                pixel = None
            else:
                pixel = round(position / duration * width)
            if pixel is None or pixel != getattr(self, "_playback_pixel", None):
                self._playback_pixel = pixel
                self.playback_position.set(position)
            total = format_replay_time(duration) if duration > 0 else "--:--"
            label = f"{format_replay_time(position)} / {total}"
            if label != getattr(self, "_playback_label", None):
                self._playback_label = label
                self.playback_time.set(label)

    def _connection_buttons(self, idle: bool) -> None:
        if hasattr(self, "camera_selector"):
            self._camera_input_controls(idle)
        self.connect_button.configure(state="normal" if idle else "disabled")
        self.demo_button.configure(state="normal" if idle else "disabled")
        self.video_button.configure(state="normal" if idle else "disabled")
        self.replay_button.configure(
            state="normal" if idle and self._test_video is not None else "disabled"
        )

    def disconnect(self) -> None:
        self._clear_debug_frames()
        self._render_command(self.renderer.reset_motion)
        if self.runtime is not None and self.runtime.alive:
            self.runtime.stop()
            self._disconnecting = True
            self.message.set("Stopping capture and inference...")
        else:
            self.runtime = None
            self.message.set("Disconnected. No camera is active.")
            self._connection_buttons(True)
        self.demo = False

    def start_demo(self) -> None:
        if self.runtime is not None and self.runtime.alive:
            self.message.set("Disconnect before entering the synthetic demo.")
            return
        self.runtime = None
        self._clear_debug_frames()
        self._unity_face_barrier = self._render_command(self.renderer.reset_motion)
        self.demo = True
        self._demo_start = time.perf_counter()
        self._connection_buttons(True)
        self.message.set("Scripted body/face motion, not camera tracking. No camera is open.")

    def open_output(self) -> None:
        if self._output_window is not None and self._output_window.winfo_exists():
            self._output_window.lift()
            return
        window = tk.Toplevel(self.root)
        window.title("TrickRoom - Synthetic Output")
        window.geometry("960x720")
        window.minsize(320, 240)
        window.configure(background="#0a121c")
        self._output_window = window
        self._output_label = ttk.Label(window, background="#0a121c", anchor="center")
        self._output_label.pack(fill="both", expand=True)

    def toggle_debug(self, name: str) -> None:
        if name not in self.debug_options:
            raise ValueError("Unknown debug view.")
        enabled = self.debug_options[name].get()
        if name == "input" and self.runtime is not None:
            self.runtime.enable_input_preview(enabled)
        if not enabled:
            pair = self._debug_windows.pop(name, None)
            self._debug_photos.pop(name, None)
            if pair is not None:
                pair[0].destroy()
            return
        if name in self._debug_windows:
            self._debug_windows[name][0].lift()
            return
        window = tk.Toplevel(self.root)
        window.title(debug_views.TITLES[name])
        window.geometry("720x720" if name != "input" else "960x720")
        window.minsize(320, 240)
        window.configure(background="black")
        label = ttk.Label(window, background="black", anchor="center")
        label.pack(fill="both", expand=True)
        self._debug_windows[name] = (window, label)

        def close_view():
            self.debug_options[name].set(False)
            self.toggle_debug(name)

        window.protocol("WM_DELETE_WINDOW", close_view)
        self._view_due[name] = 0.0

    def _clear_debug_frames(self) -> None:
        if self.runtime is not None:
            self.runtime.enable_input_preview(False)
        for name, (_window, label) in self._debug_windows.items():
            label.configure(image="")
            self._debug_photos.pop(name, None)

    def _draw_debug(self, name: str, now: float) -> None:
        state, raw = (
            self.runtime.debug_snapshot
            if self.runtime is not None and not self._disconnecting
            else (None, None)
        )
        connection = self.runtime.status.state if self.runtime is not None else "READY"
        paused = connection == "PAUSED"
        window, label = self._debug_windows[name]
        size = (
            max(320, min(1920, window.winfo_width())),
            max(240, min(1440, window.winfo_height())),
        )
        if name == "input":
            frame = debug_views.raw_input(raw, size, now)
        else:
            draw = debug_views.skeleton if name == "skeleton" else debug_views.face_mesh

            def numeric_view():
                frame = draw(state, size, now, paused=paused)
                return Image.fromarray(cv2.cvtColor(frame, cv2.COLOR_BGR2RGB))

            self._queue_draw(name, numeric_view, state, now, False, connection)
            return
        photo = ImageTk.PhotoImage(Image.fromarray(cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)))
        self._debug_photos[name] = photo
        label.configure(image=photo)

    def _observation(self, now: float) -> Observation | None:
        if self.demo:
            return demo_observation(now - self._demo_start, now, cropped=self.crop_demo.get())
        if self.runtime is not None and not self._disconnecting:
            return self.runtime.observation
        return None

    def open_tracking_debug(self) -> None:
        for name in ("skeleton", "face"):
            self.debug_options[name].set(True)
            self.toggle_debug(name)

    def toggle_unity(self) -> None:
        if self._unity_bridge is not None:
            self._unity_bridge.close()
            self._unity_stopping = True
            self.unity_button.configure(state="disabled")
            self.unity_info.set(f"Stopping {self.engine} output; camera/debug stay independent.")
            return
        try:
            value = self.unity_port.get().strip()
            if not re.fullmatch(r"\d{1,5}", value):
                raise ValueError(f"Use a {self.engine} port number from 1 to 65535.")
            if self.godot_rig is not None:
                self._unity_bridge = StudioBridge(int(value), godot_rig=self.godot_rig)
                self.unity_port.set(str(self._unity_bridge.port))
            else:
                self._unity_bridge = StudioBridge(int(value))
        except (OSError, ValueError, RuntimeError) as error:
            self.unity_info.set(
                f"Cannot start {self.engine} output. Port may be busy: "
                "stop the CLI/other GUI producer."
                if isinstance(error, OSError)
                else str(error)
            )
            return
        self._unity_stopping = False
        self.unity_button.configure(text=f"Stop {self.engine} output")
        self.unity_port_entry.configure(state="disabled")
        self._update_unity(time.perf_counter())

    def _update_unity(self, now: float) -> None:
        bridge = getattr(self, "_unity_bridge", None)
        if bridge is None:
            return
        if not bridge.alive:
            self.unity_info.set(bridge.status.error or f"OFF / {self.engine} output stopped.")
            self._unity_bridge = None
            self._unity_stopping = False
            self.unity_button.configure(text=f"Start {self.engine} output", state="normal")
            if self.godot_rig is None:
                self.unity_port_entry.configure(state="normal")
            return
        if self._unity_stopping:
            return
        runtime = self.runtime
        connected = runtime is not None and not self._disconnecting
        active = connected and runtime.status.state not in ("ERROR", "ENDED", "PAUSED")
        state = self._observation(now) if self.demo or active else None
        kind = 1 if self.demo else 2 if connected and runtime.camera.source.kind == "file" else 3
        key = (
            ("demo", round(self._demo_start * 1_000_000_000))
            if self.demo
            else ("input", getattr(self, "_unity_input_epoch", id(runtime)))
            if connected
            else ("idle", 0)
        )
        barrier = getattr(self, "_unity_face_barrier", None)
        resetting = barrier is not None and (
            not barrier.done() or barrier.cancelled() or barrier.exception() is not None
        )
        settings = None if resetting else self.render_worker.status.face_settings
        if settings is None:
            settings = getattr(self, "_unity_face_defaults", None) or FaceResponse().settings()
        settings = replace(
            settings,
            enabled=self.face_shaping.get(),
            gains=tuple(variable.get() for variable in self.face_gains.values()),
        )
        bridge.publish(
            BridgeInput(
                key,
                kind,
                state,
                MotionOptions(
                    enabled=self.rig_motion.get(),
                    space=self.rig_space.get(),
                    interpolation_delay=0,
                    relax_missing=False,
                    constrain_limbs=self.rig_constraints.get(),
                ),
                settings,
            )
        )
        status = bridge.status
        fresh = (
            state is not None
            and state.age(now) <= 0.6
            and status.kind == kind
            and now - status.sent_at <= 0.6
        )
        mode = (
            "SYNTHETIC"
            if kind == 1
            else "REPLAY"
            if kind == 2
            else "LIVE"
            if active
            else "NO INPUT"
        )
        total = len(self.godot_rig.nodes) if self.godot_rig is not None else 21
        text = (
            f"{status.connection} / {mode}\n"
            f"127.0.0.1:{bridge.port} / requests served {status.packets}\n"
            f"Last sent rig {status.valid_nodes if fresh else 0}/{total} / "
            f"face {'available' if fresh and status.face_valid else 'unavailable'}\n"
            f"Paused/stale/disconnected input hides the {self.engine} actor."
        )
        if self.unity_info.get() != text:
            self.unity_info.set(text)

    def _render_command(self, action):
        self._render_epoch += 1
        future = self.render_worker.submit(action)
        self._render_commands.append(future)
        return future

    def _pause_face_calibration(self) -> None:
        response = self.renderer.face_response
        if response.collecting is not None:
            response.apply(None, time.perf_counter())
            response.message = "Calibration cancelled: replay paused. Resume and retry."

    def _graphics_failed(self, error: Exception) -> None:
        print(f"TrickRoom: graphics failed ({type(error).__name__}); closing safely.")
        self.exit_code = 2
        self.preview.configure(image="")
        if self._output_label is not None and self._output_label.winfo_exists():
            self._output_label.configure(image="")
        self.close()
        if self._tick_id is not None:
            self.root.after_cancel(self._tick_id)
        self._tick_id = self.root.after(0, self._tick)

    def _clear_view_image(self, name: str) -> None:
        self._displayed.pop(name, None)
        if name == "preview":
            self.preview.configure(image="")
        elif name == "output":
            if self._output_label is not None and self._output_label.winfo_exists():
                self._output_label.configure(image="")
        elif name in self._debug_windows:
            self._debug_windows[name][1].configure(image="")
            self._debug_photos.pop(name, None)

    def _expire_displayed(self, now: float) -> None:
        for name, (runtime, generation, state, connection, preview, epoch) in tuple(
            self._displayed.items()
        ):
            invalid = (
                epoch != self._render_epoch or runtime is not self.runtime or self._disconnecting
            )
            if runtime is not None and not preview:
                invalid |= runtime.camera.status.generation != generation
                invalid |= runtime.status.state in ("ERROR", "STOPPED")
            frozen = (
                runtime is not None
                and connection == "PAUSED"
                and runtime.status.state == "PAUSED"
                and runtime.camera.source.kind == "file"
                and state is not None
                and state.media_time is not None
            )
            if state is not None and not preview and not frozen:
                invalid |= state.age(now) > 0.6
            if invalid:
                self._clear_view_image(name)

    def _queue_draw(self, name, action, state, now, preview_mode, connection):
        runtime = self.runtime
        self._draw_pending = (
            self.render_worker.submit(action),
            name,
            self._render_epoch,
            runtime,
            runtime.camera.status.generation if runtime is not None else 0,
            state,
            connection,
            now,
            preview_mode,
        )

    def _publish_draw(self) -> bool:
        if self._draw_pending is None:
            return False
        future, name, epoch, runtime, generation, state, connection, started, preview_mode = (
            self._draw_pending
        )
        if not future.done():
            if time.perf_counter() - started > 5:
                raise TimeoutError("The graphics worker did not finish its frame.")
            return False
        self._draw_pending = None
        image = future.result()
        if epoch != self._render_epoch or runtime is not self.runtime or self._disconnecting:
            return True
        if runtime is not None and (
            runtime.camera.status.generation != generation or runtime.status.state != connection
        ):
            return True
        frozen = (
            runtime is not None
            and runtime.camera.source.kind == "file"
            and connection == "PAUSED"
            and state is not None
            and state.media_time is not None
        )
        if (
            state is not None
            and not frozen
            and not preview_mode
            and state.age(time.perf_counter()) > 0.6
        ):
            self._clear_view_image(name)
            return True
        photo = ImageTk.PhotoImage(image)
        self._displayed[name] = (runtime, generation, state, connection, preview_mode, epoch)
        if name == "preview":
            self._photo = photo
            self.preview.configure(image=photo)
            now = time.perf_counter()
            if self._last_tick:
                self._render_fps = 1.0 / max(now - self._last_tick, 0.001)
            self._last_tick = now
        elif (
            name == "output"
            and self._output_window is not None
            and self._output_window.winfo_exists()
        ):
            self._output_photo = photo
            self._output_label.configure(image=photo)
        elif name in self._debug_windows:
            self._debug_photos[name] = photo
            self._debug_windows[name][1].configure(image=photo)
        return True

    def _render_tick(self) -> None:
        if self._closing:
            return
        try:
            if self._publish_draw():
                self._render_tick_id = self.root.after(8, self._render_tick)
                return
        except Exception as error:
            self._graphics_failed(error)
            return
        now = time.perf_counter()
        active = ["input"] if "input" in self._debug_windows else []
        if self._draw_pending is None:
            active.extend(name for name in self._debug_windows if name != "input")
            active.append("preview")
            if self._output_window is not None and self._output_window.winfo_exists():
                active.append("output")
        if not active:
            self._render_tick_id = self.root.after(8, self._render_tick)
            return
        name = min(active, key=self._view_due.__getitem__)
        if self._view_due[name] <= now:
            if name in ("preview", "output"):
                self._draw_avatar(name, now)
                rate = 60 if self.rig_motion.get() and self.render_worker.status.imported else 30
            else:
                self._draw_debug(name, now)
                rate = 15
            self._view_due[name] = now + 1 / rate
        due = min(self._view_due[name] for name in active)
        delay = max(8, round((due - time.perf_counter()) * 1000))
        self._render_tick_id = self.root.after(delay, self._render_tick)

    def _tick(self) -> None:
        now = time.perf_counter()
        if not getattr(self, "_setup_layout_fitted", True) and not self._closing:
            self._fit_setup_layout()
        self._advance_ghost_camera(now)
        if self._closing:
            if self.render_worker.error is not None:
                self.exit_code = 2
            if self.runtime is not None and self.runtime.status.forced_shutdown:
                self.exit_code = 2
            loading = (
                (self._model_thread is not None and self._model_thread.is_alive())
                or self.render_worker.alive
                or (getattr(self, "_unity_bridge", None) is not None and self._unity_bridge.alive)
            )
            if (self.runtime is None or not self.runtime.alive) and not loading:
                self.root.destroy()
            elif now - self._shutdown_started > 6.0:
                print(
                    "TrickRoom: capture, model loading or graphics exceeded the shutdown deadline."
                )
                self.exit_code = 2
                self.root.destroy()
            else:
                self.root.after(80, self._tick)
            return
        try:
            if not self.render_worker.alive:
                raise RuntimeError("The graphics worker exited unexpectedly.")
            pending = []
            for future in self._render_commands:
                if future.done():
                    future.result()
                else:
                    pending.append(future)
            self._render_commands = pending
            self._poll_model()
        except Exception as error:
            self._graphics_failed(error)
            return
        if self._disconnecting and (self.runtime is None or not self.runtime.alive):
            forced = self.runtime is not None and self.runtime.status.forced_shutdown
            self.runtime = None
            self._disconnecting = False
            self._connection_buttons(True)
            self.message.set(
                "Worker required forced shutdown. No camera is active; see terminal."
                if forced
                else "Disconnected. No camera is active."
            )
        self._update_playback()
        self._update_unity(now)
        self._expire_displayed(now)
        if now - self._last_telemetry > 0.2:
            self._update_telemetry(self._observation(now), now)
            self._last_telemetry = now
        self._tick_id = self.root.after(16, self._tick)

    def _draw_avatar(self, name: str, now: float) -> None:
        state = self._observation(now)
        status = self.runtime.status if self.runtime is not None else None
        connection = status.state if status else "READY"
        replay = self.runtime is not None and self.runtime.camera.source.kind == "file"
        motion = MotionOptions(
            enabled=self.rig_motion.get(),
            space=self.rig_space.get(),
            relax_missing=self.relax_missing.get(),
            constrain_limbs=self.rig_constraints.get(),
        )
        face_enabled = self.face_shaping.get()
        gains = tuple(variable.get() for variable in self.face_gains.values())
        preview = name == "preview"
        options = StageOptions(
            self.mirror.get(),
            self.outline.get(),
            self.skeleton.get(),
            self.grid.get(),
            self.detail.get() if preview else False,
            False,
        )
        window = self.preview if preview else self._output_window
        w = max(320, min(2560, window.winfo_width()))
        h = max(240, min(1600, window.winfo_height()))
        demo = self.demo
        renderer = self.renderer

        ghost = self.ghost_camera if self.ghost_enabled.get() else None

        def draw():
            renderer.motion_options = motion
            renderer.face_response.enabled = face_enabled
            for channel, gain in zip(CHANNELS, gains, strict=True):
                index = CHANNELS.index(channel)
                if renderer.face_response.gains[index] != gain:
                    renderer.face_response.set_gain(channel, gain)
            if ghost is not None and renderer.imported is not None and state is not None:
                frame = camera_room(ghost, w, h).pixels.copy()
                evaluation = renderer.imported.evaluate(state, now)
                batches = camera_batches(renderer.imported, evaluation, ghost, w, h)
                if batches:
                    draw_textured(frame, batches)
                return Image.fromarray(cv2.cvtColor(frame, cv2.COLOR_BGR2RGB))
            image = renderer.render(
                state,
                (w, h),
                now=now,
                options=options,
                demo=demo,
                replay=replay,
                connection=connection,
            )
            return Image.fromarray(cv2.cvtColor(image, cv2.COLOR_BGR2RGB))

        self._queue_draw(name, draw, state, now, self.render_worker.status.preview, connection)

    def _update_telemetry(self, state, now: float) -> None:
        graphics = self.render_worker.status
        self.face_response_info.set(graphics.face_message)
        frame = graphics.frame
        if self.godot_rig is not None and not graphics.imported:
            self.motion_info.set("Rig controls drive Godot. Missing regions always hide there.")
        elif not graphics.imported:
            self.motion_info.set("Built-in: measured parts. Rig controls apply to imported GLBs.")
        elif graphics.preview:
            self.motion_info.set("Bind/clip preview: live rig controls inactive.")
        elif not self.rig_motion.get():
            self.motion_info.set("Legacy image-space rig; strict missing-part visibility.")
        elif frame is not None and frame.evaluation.tracking_states is not None:
            counts = Counter(frame.evaluation.tracking_states.values())
            self.motion_info.set(
                f"{self.rig_space.get().upper()} rig / "
                + "  ".join(f"{name}:{count}" for name, count in sorted(counts.items()))
                + "\nHeld/rest poses are not detections."
            )
        else:
            self.motion_info.set("Rig waiting for fresh tracking.")
        if self.demo:
            self.mode_label.set("DEMO / no camera access")
            self.capture_info.set(f"Scripted demo / Display {self._render_fps:.0f}/s")
            self.frame_info.set("Not a live tracking measurement")
        elif self.runtime is not None:
            status, capture = self.runtime.status, self.runtime.camera.status
            replay = self.runtime.camera.source.kind == "file"
            input_label = "VIDEO REPLAY" if replay else "LIVE INPUT"
            self.mode_label.set(f"{input_label} / {capture.state}")
            if status.state == "ERROR":
                self.mode_label.set("ERROR / SYNTHETIC OUTPUT ONLY")
                self.message.set(status.message)
                if not self.runtime.alive:
                    self._connection_buttons(True)
            elif status.state == "ENDED":
                self.mode_label.set("REPLAY ENDED")
                self.message.set("Replay finished. Seek on the timeline or press Play to restart.")
                if not self.runtime.alive:
                    self._connection_buttons(True)
            elif status.state == "PAUSED":
                self.mode_label.set("VIDEO REPLAY / PAUSED")
                self.message.set("Replay paused. Drag the timeline to inspect another position.")
            elif capture.message:
                self.message.set(capture.message)
            elif capture.state == "STREAMING":
                self.message.set(
                    "Video replay drives the synthetic view. No live camera or recording is active."
                    if replay
                    else "One performer. Keep face and limbs visible; no recording is active."
                )
            rate_label = "Replay" if replay else "Capture"
            self.capture_info.set(
                "Replay paused / no new inference"
                if status.state == "PAUSED"
                else f"{rate_label} {capture.fps:.1f}/s / Track {status.fps:.1f}/s"
            )
            self.frame_info.set(
                f"{capture.size[0]}x{capture.size[1]} / skipped {status.dropped}\n"
                + (f"Observation age {state.age(now) * 1000:.0f} ms" if state else "Acquiring...")
            )
        else:
            self.mode_label.set("READY / NO CAMERA")
            self.capture_info.set("Capture -- / Inference --")
            self.frame_info.set("No input frames")
        paused = self.runtime is not None and self.runtime.status.state == "PAUSED"
        sample_time = state.completed_at if paused and state is not None else now
        fresh = state is not None and state.age(sample_time) <= 0.6
        body = state.body_status(sample_time) if state else "WAITING"
        count = state.visible_joints if fresh else 0
        prefix = "DEMO / " if self.demo else "PAUSED SAMPLE / " if paused else ""
        self.body_info.set(f"Body: {prefix}{body} ({count}/33)")
        face = state.face if fresh else None
        self.face_info.set(
            "Face: DEMO (scripted)"
            if self.demo
            else "Face: PAUSED SAMPLE"
            if paused and face
            else "Face: TRACKED (head crop)"
            if face and face.crop_used
            else "Face: TRACKED"
            if face
            else "Face: UNAVAILABLE / pose head only"
        )
        if face:
            self.pose_info.set(
                f"Pitch {face.pitch:+.0f}  Yaw {face.yaw:+.0f}  Roll {face.roll:+.0f}"
            )
            ex = face.expression
            values = (ex.blink_left, ex.blink_right, ex.jaw_open, ex.smile)
        else:
            self.pose_info.set("Pitch --   Yaw --   Roll --")
            values = (0.0,) * 4
        for variable, value in zip(self.meters.values(), values, strict=True):
            variable.set(value)
        if graphics.preview:
            self.mode_label.set("MODEL PREVIEW / " + graphics.mode)

    def close(self) -> None:
        if self._closing:
            return
        self._closing = True
        if getattr(self, "_unity_bridge", None) is not None:
            self._unity_bridge.close()
        self.render_worker.close()
        if self._render_tick_id is not None:
            self.root.after_cancel(self._render_tick_id)
            self._render_tick_id = None
        self._shutdown_started = time.perf_counter()
        self.demo = False
        self._clear_debug_frames()
        if self.runtime is not None:
            self.runtime.stop()
            self.message.set("Closing camera and inference; please wait...")
