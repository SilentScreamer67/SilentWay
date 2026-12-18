# /// script
# requires-python = ">=3.12"
# dependencies = []
# ///
"""Proportion experiment for the film. build.py works independently of this file."""


def standard_o():
    width = 525
    height = 564
    return width, height, 130, 105


def dimensions():
    width, height, side, top = standard_o()
    scale = 564 / height
    width = width * scale
    side = side * scale
    top = top * scale
    return width, side, top


def squeeze(x, width):
    factor = 392 / width
    return x * factor


def adjust(side, top, horizontal, vertical):
    side += (112 - side) * horizontal
    top += (98 - top) * vertical
    return side, top


def opening(width, height, side, top):
    inner_width = width - 2 * side
    inner_height = height - 2 * top
    return inner_width, inner_height


if __name__ == "__main__":
    width, side, top = dimensions()
    print("Standard o at height 564", width, side, top)
    side = squeeze(side, width)
    print("Squeezed", 392, side, top)
    side, top = adjust(side, top, 1, 1)
    print("Adjusted", 392, side, top)
    print("Opening", *opening(392, 564, side, top))
