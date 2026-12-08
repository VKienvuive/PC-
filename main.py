"""Application entry point."""
from __future__ import annotations

import tkinter as tk
from src.gui import PowerApp


def main() -> None:
    root = tk.Tk()
    PowerApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()
