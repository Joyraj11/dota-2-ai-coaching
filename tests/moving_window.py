"""A window that never stops changing, so that the benchmark has frames to capture."""

import itertools
import tkinter

root = tkinter.Tk()
root.title("Capture Test")
root.geometry("640x480+50+50")
root.attributes("-topmost", True)
canvas = tkinter.Canvas(root, bg="black")
canvas.pack(fill="both", expand=True)
bar = canvas.create_rectangle(0, 0, 60, 480, fill="orange")


def move(step=itertools.count()):  # noqa: B008
    x = next(step) * 5 % 600
    canvas.coords(bar, x, 0, x + 60, 480)
    root.after(16, move)


move()
root.mainloop()
