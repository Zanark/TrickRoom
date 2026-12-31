"""Local, scalable desktop surfaces and controls; no downloaded fonts or web UI."""

from __future__ import annotations

import math
import tkinter as tk
from dataclasses import dataclass
from tkinter import font, ttk

from PIL import Image, ImageDraw, ImageTk


@dataclass(frozen=True)
class Palette:
    canvas: str
    surface: str
    subtle: str
    text: str
    muted: str
    border: str
    accent: str
    accent_hover: str
    accent_soft: str
    on_accent: str
    warning: str
    warning_soft: str
    disabled: str


PALETTES = {
    "light": Palette(
        "#eef5f4",
        "#ffffff",
        "#e4eeec",
        "#153638",
        "#536e70",
        "#c4d7d3",
        "#08776d",
        "#056359",
        "#d8eee8",
        "#ffffff",
        "#8a5100",
        "#fff0d5",
        "#718985",
    ),
    "dark": Palette(
        "#081c23",
        "#102c35",
        "#193c45",
        "#e7f5f1",
        "#a7c7c5",
        "#31565c",
        "#70d9bd",
        "#95e8cd",
        "#1c4946",
        "#082f2c",
        "#ffd08a",
        "#443b27",
        "#82a4a7",
    ),
}

THEME_NAMES = {"light": "HarborDaylight", "dark": "DeepSeaFoam"}


class StudioTheme:
    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        self.style = ttk.Style(root)
        self.style.theme_use("clam")
        families = set(font.families(root))
        self.family = next(
            (
                name
                for name in ("Segoe UI", "SF Pro Text", "Noto Sans", "DejaVu Sans")
                if name in families
            ),
            font.nametofont("TkDefaultFont", root=root).actual("family"),
        )
        self.images: dict[tuple[str, str], ImageTk.PhotoImage] = {}
        self._compiled: set[str] = set()
        self._native_themes = {name: f"TrickRoom.{title}" for name, title in THEME_NAMES.items()}
        for native in self._native_themes.values():
            self.style.theme_create(native, parent="clam")
        self.name = "light"
        self.palette = PALETTES[self.name]
        self.apply("dark")
        self.apply("light")

    def _photo(self, key: str, image: Image.Image) -> ImageTk.PhotoImage:
        photo = ImageTk.PhotoImage(image, master=self.root)
        self.images[self.name, key] = photo
        return photo

    def _surface_image(self, key: str, fill: str, outline: str | None) -> Image.Image:
        width = height = 32
        scale = 3
        on_canvas = key.split("-")[0] in {
            "Nav",
            "SelectedNav",
            "SelectedTheme",
            "Quiet",
            "Badge",
            "Warning",
            "card",
        }
        image = Image.new(
            "RGB",
            (width * scale, height * scale),
            self.palette.canvas if on_canvas else self.palette.surface,
        )
        draw = ImageDraw.Draw(image)
        draw.rounded_rectangle(
            (scale, scale, (width - 1) * scale, (height - 1) * scale),
            radius=8 * scale,
            fill=fill,
            outline=outline,
            width=(2 if outline == self.palette.accent else 1) * scale,
        )
        return image.resize((width, height), Image.Resampling.LANCZOS)

    def _button(self, role: str, fill: str, hover: str, foreground: str) -> str:
        p = self.palette
        element = f"{self.name}.{role}.surface"
        # Native fill plus four fixed corners avoids tiling a button-sized bitmap.
        corners = self._corners(
            role,
            (
                ("normal", fill, None),
                ("disabled", p.subtle, None),
                ("pressed", hover, p.accent),
                ("focus", fill, p.accent),
                ("active", hover, None),
            ),
        )
        name = "TButton" if role == "button" else f"{role}.TButton"
        self.style.layout(
            name,
            [
                (
                    "Frame.border",
                    {
                        "sticky": "nsew",
                        "children": [
                            ("Button.focus", {"sticky": "nsew"}),
                            *corners,
                            (
                                "Button.padding",
                                {
                                    "sticky": "nsew",
                                    "children": [
                                        ("Button.label", {"sticky": "nsew"}),
                                    ],
                                },
                            ),
                        ],
                    },
                ),
            ],
        )
        self.style.configure(
            name,
            foreground=foreground,
            background=fill,
            padding=(7, 4),
            font=(self.family, 10),
            anchor="center",
            borderwidth=0,
            focusthickness=2,
            focuscolor=p.accent,
        )
        self.style.map(
            name,
            foreground=[("disabled", p.disabled)],
            background=[
                ("disabled", p.subtle),
                ("pressed", hover),
                ("focus", fill),
                ("active", hover),
            ],
        )
        return element

    def _corners(
        self, role: str, states: tuple[tuple[str, str, str | None], ...]
    ) -> list[tuple[str, dict[str, str]]]:
        images = {
            state: self._surface_image(role, color, outline) for state, color, outline in states
        }
        corners = []
        for anchor, box in (
            ("nw", (0, 0, 9, 9)),
            ("ne", (23, 0, 32, 9)),
            ("sw", (0, 23, 9, 32)),
            ("se", (23, 23, 32, 32)),
        ):
            corner = f"{self.name}.{role}.corner.{anchor}"
            if corner not in self.style.element_names():
                variants = {
                    state: self._photo(f"{role}-{state}-{anchor}", image.crop(box))
                    for state, image in images.items()
                }
                self.style.element_create(
                    corner,
                    "image",
                    variants["normal"],
                    *((state, variants[state]) for state in variants if state != "normal"),
                )
            corners.append((corner, {"sticky": anchor}))
        return corners

    def _field(self) -> tuple[str, list[tuple[str, dict[str, str]]]]:
        p = self.palette
        element = f"{self.name}.field"
        if element not in self.style.element_names():
            self.style.element_create(element, "from", "clam", "Frame.border")
        return element, self._corners(
            "field",
            (
                ("normal", p.subtle, p.border),
                ("disabled", p.subtle, None),
                ("focus", p.surface, p.accent),
            ),
        )

    def _switch(self) -> str:
        p = self.palette
        element = f"{self.name}.Checkbutton.indicator"
        if element not in self.style.element_names():
            variants = {}
            for selected, disabled in ((False, False), (True, False), (False, True), (True, True)):
                image = Image.new("RGBA", (34 * 3, 22 * 3))
                draw = ImageDraw.Draw(image)
                fill = p.disabled if disabled else p.accent if selected else p.border
                draw.rounded_rectangle((3, 9, 99, 57), radius=24, fill=fill)
                x = 53 if selected else 9
                draw.ellipse((x, 15, x + 34, 49), fill=p.on_accent if selected else p.surface)
                variants[selected, disabled] = self._photo(
                    f"switch-{selected}-{disabled}",
                    image.resize((34, 22), Image.Resampling.LANCZOS),
                )
            self.style.element_create(
                element,
                "image",
                variants[False, False],
                ("disabled", "selected", variants[True, True]),
                ("disabled", variants[False, True]),
                ("selected", variants[True, False]),
            )
        return element

    def _slider(self) -> tuple[str, str]:
        p = self.palette
        track, thumb = f"{self.name}.Scale.trough", f"{self.name}.Scale.slider"
        if thumb not in self.style.element_names():
            variants = {}
            for state in ("normal", "focus", "disabled"):
                image = Image.new("RGB", (72, 72), p.surface)
                draw = ImageDraw.Draw(image)
                if state == "focus":
                    draw.ellipse((3, 3, 69, 69), outline=p.accent, width=5)
                draw.ellipse(
                    (12, 12, 60, 60),
                    fill=p.disabled if state == "disabled" else p.accent,
                )
                variants[state] = self._photo(
                    f"slider-{state}",
                    image.resize((24, 24), Image.Resampling.LANCZOS),
                )
            self.style.element_create(
                thumb,
                "image",
                variants["normal"],
                ("disabled", variants["disabled"]),
                ("focus", variants["focus"]),
            )
            image = Image.new("RGB", (1536, 72), p.surface)
            ImageDraw.Draw(image).rounded_rectangle((0, 30, 1536, 42), radius=6, fill=p.border)
            self.style.element_create(
                track,
                "image",
                self._photo(
                    "scale-track",
                    image.resize((512, 24), Image.Resampling.LANCZOS),
                ),
                border=(2, 0, 2, 0),
                width=24,
                height=24,
                sticky="we",
            )
        return track, thumb

    def apply(self, name: str) -> None:
        if name not in PALETTES:
            raise ValueError("Choose the light or dark Studio theme.")
        self.name, self.palette = name, PALETTES[name]
        p, s = self.palette, self.style
        native = self._native_themes[name]
        if s.theme_use() != native:
            s.theme_use(native)
        self.root.configure(background=p.canvas)
        self._combobox_defaults()
        if name in self._compiled:
            return
        s.configure(".", background=p.surface, foreground=p.text, font=(self.family, 10))
        s.configure("TFrame", background=p.surface, borderwidth=0)
        s.configure("App.TFrame", background=p.canvas)
        s.configure("Stage.TFrame", background="#0a121c")
        s.layout(
            "Card.TFrame",
            [
                (
                    "null",
                    {
                        "sticky": "nsew",
                        "children": [
                            ("Frame.border", {"sticky": "nsew"}),
                            *self._corners("card", (("normal", p.surface, p.border),)),
                        ],
                    },
                )
            ],
        )
        s.configure(
            "Card.TFrame",
            background=p.surface,
            borderwidth=1,
            bordercolor=p.border,
            lightcolor=p.border,
            darkcolor=p.border,
            relief="solid",
        )
        s.configure("TLabel", background=p.surface, foreground=p.text, padding=0)
        s.configure("App.TLabel", background=p.canvas, foreground=p.text)
        s.configure("Muted.TLabel", foreground=p.muted)
        s.configure("AppMuted.TLabel", background=p.canvas, foreground=p.muted)
        s.configure("Title.TLabel", background=p.canvas, font=(self.family, 22, "bold"))
        s.configure("Page.TLabel", font=(self.family, 17, "bold"))
        s.configure("Section.TLabel", font=(self.family, 11, "bold"))
        s.configure("Caption.TLabel", foreground=p.muted, font=(self.family, 9))
        s.configure(
            "AppCaption.TLabel", background=p.canvas, foreground=p.muted, font=(self.family, 9)
        )
        s.configure("Mono.TLabel", foreground=p.muted, font=(self.family, 9))
        self._button("button", p.subtle, p.accent_soft, p.text)
        self._button("Accent", p.accent, p.accent_hover, p.on_accent)
        self._button("Section", p.surface, p.subtle, p.text)
        self._button("Icon", p.surface, p.subtle, p.muted)
        s.configure("Icon.TButton", padding=0)
        self._button("Nav", p.canvas, p.subtle, p.muted)
        self._button("SelectedNav", p.accent_soft, p.accent_soft, p.accent)
        self._button("SelectedTheme", p.accent_soft, p.accent_soft, p.accent)
        self._button("Quiet", p.canvas, p.subtle, p.muted)
        s.configure("Section.TButton", anchor="w", font=(self.family, 11, "bold"), padding=(3, 2))
        for role in ("Nav", "SelectedNav"):
            s.configure(
                f"{role}.TButton",
                anchor="w",
                background=p.accent_soft if role == "SelectedNav" else p.canvas,
                font=(self.family, 11, "bold" if role == "SelectedNav" else "normal"),
                padding=(6, 3),
            )
        for role in ("Quiet", "SelectedTheme"):
            s.configure(
                f"{role}.TButton",
                background=p.accent_soft if role == "SelectedTheme" else p.canvas,
                padding=(5, 3),
                font=(self.family, 10),
            )
        for role, fill, foreground in (
            ("Badge", p.accent_soft, p.accent),
            ("Warning", p.warning_soft, p.warning),
        ):
            s.layout(
                f"{role}.TLabel",
                [
                    (
                        "Frame.border",
                        {
                            "sticky": "nsew",
                            "children": [
                                *self._corners(role, (("normal", fill, None),)),
                                (
                                    "Label.padding",
                                    {
                                        "sticky": "nsew",
                                        "children": [
                                            ("Label.label", {"sticky": "nsew"}),
                                        ],
                                    },
                                ),
                            ],
                        },
                    )
                ],
            )
            s.configure(
                f"{role}.TLabel",
                foreground=foreground,
                background=fill,
                borderwidth=0,
                padding=(10, 6),
                font=(self.family, 9),
            )
        field, field_corners = self._field()
        arrows = {}
        for family, direction in (
            ("Combobox", "down"),
            ("Spinbox", "up"),
            ("Spinbox", "down"),
        ):
            arrow = f"{name}.{family}.{direction}arrow"
            if arrow not in s.element_names():
                s.element_create(
                    arrow,
                    "image",
                    self.icon(direction, size=14 if family == "Combobox" else 9),
                )
            arrows[family, direction] = arrow
        for name_, family in (
            ("TEntry", "Entry"),
            ("TCombobox", "Combobox"),
            ("TSpinbox", "Spinbox"),
        ):
            children = [("Button.focus", {"sticky": "nsew"}), *field_corners]
            if family == "Combobox":
                children.append((arrows["Combobox", "down"], {"side": "right", "sticky": ""}))
            elif family == "Spinbox":
                children.append(
                    (
                        "null",
                        {
                            "side": "right",
                            "sticky": "",
                            "children": [
                                (arrows["Spinbox", "up"], {"side": "top", "sticky": "e"}),
                                (arrows["Spinbox", "down"], {"side": "bottom", "sticky": "e"}),
                            ],
                        },
                    )
                )
            children.append(
                (
                    f"{family}.padding",
                    {
                        "sticky": "nsew",
                        "children": [
                            (f"{family}.textarea", {"sticky": "nsew"}),
                        ],
                    },
                )
            )
            s.layout(name_, [(field, {"sticky": "nsew", "children": children})])
            s.configure(
                name_,
                fieldbackground=p.subtle,
                foreground=p.text,
                insertcolor=p.text,
                background=p.subtle,
                arrowcolor=p.muted,
                borderwidth=0,
                padding=(5, 2),
                focusthickness=2,
                focuscolor=p.accent,
            )
            s.map(
                name_,
                foreground=[("disabled", p.disabled), ("readonly", p.text)],
                fieldbackground=[("readonly", p.subtle), ("focus", p.surface)],
                background=[("focus", p.surface)],
            )
        s.layout(
            "TCheckbutton",
            [
                (
                    "Checkbutton.padding",
                    {
                        "sticky": "nsew",
                        "children": [
                            (self._switch(), {"side": "left", "sticky": ""}),
                            (
                                "Checkbutton.focus",
                                {
                                    "side": "left",
                                    "sticky": "w",
                                    "children": [
                                        ("Checkbutton.label", {"sticky": "nsew"}),
                                    ],
                                },
                            ),
                        ],
                    },
                )
            ],
        )
        s.configure(
            "TCheckbutton",
            background=p.surface,
            foreground=p.text,
            padding=(0, 5),
            wraplength=240,
            focuscolor=p.accent,
        )
        s.map(
            "TCheckbutton",
            background=[("active", p.surface)],
            foreground=[("disabled", p.disabled)],
        )
        s.configure(
            "Workspace.TNotebook",
            background=p.surface,
            borderwidth=0,
            tabmargins=0,
            bordercolor=p.surface,
            lightcolor=p.surface,
            darkcolor=p.surface,
        )
        s.layout("Workspace.TNotebook.Tab", [])
        s.configure(
            "Vertical.TScrollbar",
            troughcolor=p.surface,
            background=p.border,
            bordercolor=p.surface,
            lightcolor=p.border,
            darkcolor=p.border,
            borderwidth=0,
            arrowsize=10,
            gripcount=0,
        )
        s.layout(
            "Vertical.TScrollbar",
            [
                (
                    "Vertical.Scrollbar.trough",
                    {
                        "sticky": "ns",
                        "children": [
                            ("Vertical.Scrollbar.thumb", {"sticky": "nsew"}),
                        ],
                    },
                )
            ],
        )
        s.map("Vertical.TScrollbar", background=[("active", p.muted), ("pressed", p.muted)])
        s.configure(
            "Horizontal.TScale",
            background=p.surface,
            troughcolor=p.subtle,
            bordercolor=p.surface,
            lightcolor=p.border,
            darkcolor=p.border,
            borderwidth=0,
            sliderlength=18,
            sliderthickness=14,
        )
        track, thumb = self._slider()
        s.layout(
            "Horizontal.TScale",
            [
                (
                    "Horizontal.Scale.focus",
                    {
                        "sticky": "nsew",
                        "children": [
                            (
                                "Horizontal.Scale.padding",
                                {
                                    "sticky": "nsew",
                                    "children": [
                                        (
                                            track,
                                            {
                                                "sticky": "we",
                                                "children": [
                                                    (thumb, {"side": "left", "sticky": ""}),
                                                ],
                                            },
                                        ),
                                    ],
                                },
                            ),
                        ],
                    },
                ),
            ],
        )
        s.configure(
            "Horizontal.TProgressbar",
            background=p.accent,
            troughcolor=p.subtle,
            lightcolor=p.accent,
            darkcolor=p.accent,
            bordercolor=p.surface,
            borderwidth=0,
            thickness=6,
        )
        self._compiled.add(name)

    def _combobox_defaults(self) -> None:
        p = self.palette
        for option, value in (
            ("background", p.surface),
            ("foreground", p.text),
            ("selectBackground", p.accent_soft),
            ("selectForeground", p.text),
            ("font", (self.family, 10)),
        ):
            self.root.option_add(f"*TCombobox*Listbox.{option}", value)

    def icon(self, kind: str, *, selected: bool = False, size: int = 22) -> ImageTk.PhotoImage:
        key = f"icon-{kind}-{selected}-{size}"
        existing = self.images.get((self.name, key))
        if existing is not None:
            return existing
        p, scale = self.palette, 3
        color = p.accent if selected else p.muted
        image = Image.new("RGBA", (24 * scale, 24 * scale))
        d = ImageDraw.Draw(image)

        def line(points):
            d.line(
                [(round(x * scale), round(y * scale)) for x, y in points],
                fill=color,
                width=2 * scale,
            )

        def rect(bounds, radius=2):
            d.rounded_rectangle(
                tuple(round(v * scale) for v in bounds),
                radius=radius * scale,
                outline=color,
                width=2 * scale,
            )

        def ellipse(bounds):
            d.ellipse(tuple(round(v * scale) for v in bounds), outline=color, width=2 * scale)

        if kind == "Start":
            rect((3, 7, 21, 20))
            rect((7, 4, 14, 7), 1)
            ellipse((8, 10, 16, 18))
        elif kind == "Avatar":
            ellipse((8, 3, 16, 11))
            rect((4, 14, 20, 21), 4)
        elif kind == "Motion":
            line([(2, 12), (6, 12), (9, 5), (14, 19), (17, 12), (22, 12)])
        elif kind == "Outputs":
            rect((3, 3, 21, 16))
            line([(7, 21), (17, 21)])
            line([(12, 16), (12, 21)])
        elif kind == "Debug":
            rect((7, 5, 17, 20), 4)
            line([(12, 5), (12, 20)])
            for y in (8, 13, 18):
                line([(3, y - 1), (7, y)])
                line([(17, y), (21, y - 1)])
        elif kind == "search":
            ellipse((3, 3, 16, 16))
            line([(15, 15), (21, 21)])
        elif kind == "sun":
            ellipse((7, 7, 17, 17))
            for angle in range(0, 360, 45):
                a = math.radians(angle)
                line(
                    [
                        (12 + math.cos(a) * 8, 12 + math.sin(a) * 8),
                        (12 + math.cos(a) * 11, 12 + math.sin(a) * 11),
                    ]
                )
        elif kind == "moon":
            d.ellipse((3 * scale, 3 * scale, 21 * scale, 21 * scale), fill=color)
            d.ellipse((9 * scale, 0, 24 * scale, 15 * scale), fill=(0, 0, 0, 0))
        elif kind == "down":
            line([(6, 9), (12, 15), (18, 9)])
        elif kind == "up":
            line([(6, 15), (12, 9), (18, 15)])
        elif kind == "right":
            line([(9, 6), (15, 12), (9, 18)])
        elif kind == "shield":
            line([(12, 2), (20, 5), (19, 15), (12, 22), (5, 15), (4, 5), (12, 2)])
            line([(8, 12), (11, 15), (16, 9)])
        elif kind == "brand":
            d.rounded_rectangle((0, 0, 72, 72), radius=18, fill=p.accent)
            color = p.on_accent
            line([(12, 5), (19, 9), (19, 17), (12, 21), (5, 17), (5, 9), (12, 5)])
            line([(5, 9), (12, 13), (19, 9)])
            line([(12, 13), (12, 21)])
        else:
            raise ValueError(f"Unknown Studio icon: {kind}")
        return self._photo(key, image.resize((size, size), Image.Resampling.LANCZOS))
