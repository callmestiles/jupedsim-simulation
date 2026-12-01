"""Save the v2 layout as pictures: the whole campus, plus close-ups of the cafe porch
and the terrace. Run from the project folder:  python show_layout.py
Output: figures/layout_v2.png, figures/layout_v2_porch.png, figures/layout_v2_terrace.png
"""

import os

import matplotlib.pyplot as plt

from plotting import plot_layout
from routes import build_layout

os.makedirs("figures", exist_ok=True)
area, _ = build_layout()

views = [
    ("layout_v2.png", None, (10, 9)),  # whole campus
    (
        "layout_v2_porch.png",
        ((2, 17), (-72, -60)),
        (7, 6),
    ),  # cafe porch (B6 -> B7 -> B8)
    (
        "layout_v2_terrace.png",
        ((20, 47), (-84, -72)),
        (9, 5),
    ),  # terrace: B10, M, C5a, strip, pockets, gate
]
for name, window, size in views:
    fig, ax = plt.subplots(figsize=size)
    plot_layout(area, ax=ax, places=True)
    if window:
        (x0, x1), (y0, y1) = window
        ax.set_xlim(x0, x1)
        ax.set_ylim(y0, y1)
        ax.get_legend().remove()
    fig.tight_layout()
    fig.savefig(os.path.join("figures", name), dpi=200)
    plt.close(fig)
    print("saved", os.path.join("figures", name))
