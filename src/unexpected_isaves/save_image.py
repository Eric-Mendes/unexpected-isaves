import glob
import json
import os
from typing import Callable, Dict, Iterator, List, Optional, Tuple, Union

import numpy as np
from PIL import Image

from . import excel, rubiks


def to_excel(
    image: Union[Image.Image, str, os.PathLike],
    path: Union[str, os.PathLike],
    lower_image_size_by: int = 10,
    image_position: Tuple[int, int] = (0, 0),
    **spreadsheet_kwargs,
) -> None:
    """
    - Coded originally on https://github.com/Eric-Mendes/image2excel

    Saves an image as a `.xlsx` file by coloring its cells each pixel's color.

    Args
        image: Your image opened using the `PIL.Image` module or the image's path.
        path: The path that you want to save your output file. Example: `/home/user/Documents/my_image.xlsx`.
        lower_image_size_by: A factor that the function will divide your image's dimensions by. Defaults to `10`. It is very important that you lower your image's dimensions because a big image might take the function a long time to process plus your spreadsheet will probably take a long time to load on any software that you use to open it.
        image_position: a tuple determining the position of the top leftmost pixel. Cannot have negative values. Defaults to `(0,0)`.
        **spreadsheet_kwargs: Optional parameters to tweak the spreadsheet's appearance. The default values on `row_height` and `column_width` were specifically thought out so that they make the cells squared, however - as any hardcoded value - they might not do the trick on your device. That is when you might want to tweak them a little bit.
            row_height (`float`): the rows' height. Defaults to `15`.
            column_width (`float`): the columns' width. Defaults to `2.3`.
            delete_cell_value (`bool`): wheter to keep or not the text corresponding to that color. Defaults to `True`.
            zoom_scale (`int`): how much to zoom in or out on the spreadsheet. Defaults to `20` which seems to be the default max zoom out on most spreadsheet softwares.

    Returns
        `None`, but outputs a `.xlsx` file on the given `path`.
    """
    excel.to_excel(
        image,
        path,
        lower_image_size_by,
        image_position,
        **spreadsheet_kwargs,
    )


# Minecraft version to data pack version relation can be found at https://minecraft.wiki/w/Pack_format.
# Each item is (first version, last version, data pack format).
# Feel free to help us keep updated by contributing.
_DATAPACK_FORMATS = [
    ("1.13", "1.14.4", 4),
    ("1.15", "1.16.1", 5),
    ("1.16.2", "1.16.5", 6),
    ("1.17", "1.17.1", 7),
    ("1.18", "1.18.1", 8),
    ("1.18.2", "1.18.2", 9),
    ("1.19", "1.19.3", 10),
    ("1.19.4", "1.19.4", 12),
    ("1.20", "1.20.1", 15),
    ("1.20.2", "1.20.2", 18),
    ("1.20.3", "1.20.4", 26),
    ("1.20.5", "1.20.6", 41),
    ("1.21", "1.21.1", 48),
    ("1.21.2", "1.21.3", 57),
    ("1.21.4", "1.21.4", 61),
    ("1.21.5", "1.21.5", 71),
    ("1.21.6", "1.21.6", 80),
    ("1.21.7", "1.21.8", 81),
    ("1.21.9", "1.21.10", (88, 0)),
    ("1.21.11", "1.21.11", (94, 1)),
    ("26.1", "26.1.2", (101, 1)),
    ("26.2", "26.2", (107, 1)),
    ("26.3", "26.3", (121, 0)),
    ("26.4", "26.4", (129, 0)),
]

_TICKS_PER_SECOND = 20


def _parse_version(version: str) -> Tuple[int, ...]:
    """Turns "1.21.4" into (1, 21, 4), so that 1.21.10 is newer than 1.21.9."""
    try:
        parts = [int(part) for part in version.split(".")]
    except ValueError:
        parts = []
    if not 2 <= len(parts) <= 3:
        raise ValueError(f"Invalid minecraft_version: {version!r}.")
    return tuple(parts + [0] * (3 - len(parts)))


def _get_datapack_format(minecraft_version: str) -> Union[int, Tuple[int, int]]:
    version = _parse_version(minecraft_version)
    for first, last, datapack_format in _DATAPACK_FORMATS:
        if _parse_version(first) <= version <= _parse_version(last):
            return datapack_format
    raise ValueError(
        "Unsupported minecraft_version. If you feel like this is a mistake, open an issue at https://github.com/Eric-Mendes/unexpected-isaves/issues to let us know."
    )


def __to_minecraft_save(
    res: List[str],
    path: str,
    minecraft_version: str = "1.18.2",
    extra_functions: Optional[Dict[str, List[str]]] = None,
) -> None:
    # Getting the name that the image should have via the given path
    image_name = os.path.splitext(os.path.split(path)[1])[0]

    datapack_format = _get_datapack_format(minecraft_version)
    pack = {
        "description": f"This datapack will generate the image ({image_name}) in your world",
    }
    if isinstance(datapack_format, tuple):
        # From 1.21.9 on, a range of [major, minor] formats replaces `pack_format`
        pack["min_format"] = list(datapack_format)
        pack["max_format"] = list(datapack_format)
    else:
        pack["pack_format"] = datapack_format

    # The folder was renamed on 1.21
    folder = (
        "function"
        if _parse_version(minecraft_version) >= _parse_version("1.21")
        else "functions"
    )
    tags_path = f"{path}/data/minecraft/tags/{folder}"
    functions_path = f"{path}/data/pixelart-map/{folder}"

    os.makedirs(tags_path, exist_ok=True)
    os.makedirs(functions_path, exist_ok=True)

    # Cleans the steps of a previous run, otherwise they would mix with the new ones
    for pattern in ("step_*", "start", "reset"):
        for old_file in glob.glob(
            f"{glob.escape(functions_path)}/{pattern}.mcfunction"
        ):
            os.remove(old_file)

    with open(f"{path}/pack.mcmeta", "w") as file:
        file.write(json.dumps({"pack": pack}, indent=4))
    for tag in ("load", "tick"):
        with open(f"{tags_path}/{tag}.json", "w") as file:
            file.write(json.dumps({"values": [f"pixelart-map:{tag}"]}, indent=4))

    functions = {"tick": [], "load": res, **(extra_functions or {})}
    for name, commands in functions.items():
        with open(f"{functions_path}/{name}.mcfunction", "w") as file:
            file.write("\n".join(commands))


def _nearest_blocks(image: Image.Image, palette: str) -> List[List[str]]:
    """Maps each pixel to the block of the palette with the closest color."""
    filename = {"map": "blocks.json", "texture": "blocks_texture.json"}[palette]
    with open(os.path.join(os.path.dirname(__file__), filename), "r") as file:
        blocks = json.load(file)

    # Signed integers: subtracting the image's original uint8 values would overflow
    colors = np.array([item["rgb"] for item in blocks], dtype=np.int64)
    pixels = np.array(image, dtype=np.int64)

    # Calculates the "distance" between two RGB colors as if they
    # were points in a 3-dimensional space.
    # The closer they are, the more they look like each other.
    return [
        [
            "minecraft:" + blocks[i]["blocks"][0]
            for i in ((row[:, None, :] - colors[None]) ** 2).sum(axis=2).argmin(axis=1)
        ]
        for row in pixels
    ]


def _runs(rows: List[List[str]]) -> Iterator[Tuple[int, int, int, str]]:
    """Groups equal neighbors. Yields (row, first column, last column, block)."""
    for r, row in enumerate(rows):
        first = 0
        for c in range(1, len(row) + 1):
            if c == len(row) or row[c] != row[first]:
                yield r, first, c - 1, row[first]
                first = c


def _animation(
    rows: List[List[str]], fill: Callable[[int, int, int, str], str], seconds: float
) -> Dict[str, List[str]]:
    """
    Splits the build into `step_N` functions with about the same number of blocks,
    each one scheduling the next.
    """
    height, width = len(rows), len(rows[0])
    total = height * width
    ticks = max(1, round(seconds * _TICKS_PER_SECOND))
    steps = min(ticks, total)
    commands: List[List[str]] = [[] for _ in range(steps)]

    def step_of(cell):
        return cell * steps // total

    # Bottom row first, just like a person would build it
    for r, first, last, block in _runs(rows):
        offset = (height - 1 - r) * width
        while first <= last:
            step = step_of(offset + first)
            # Last cell that belongs to this step
            end = min(last, ((step + 1) * total - 1) // steps - offset)
            commands[step].append((offset + first, fill(r, first, end, block)))
            first = end + 1

    functions = {}
    for step, items in enumerate(commands):
        functions[f"step_{step}"] = [command for _, command in sorted(items)]
        if step + 1 < steps:
            # When there are more ticks than blocks, some steps wait longer
            delay = (step + 1) * ticks // steps - step * ticks // steps
            functions[f"step_{step}"].append(
                f"schedule function pixelart-map:step_{step + 1} {delay}t"
            )

    reset = [f"schedule clear pixelart-map:step_{step}" for step in range(1, steps)]
    reset += [fill(r, 0, width - 1, "minecraft:air") for r in range(height)]
    functions["reset"] = reset
    functions["start"] = ["function pixelart-map:reset", "function pixelart-map:step_0"]
    return functions


def to_minecraft(
    image: Union[Image.Image, str],
    path: str,
    lower_image_size_by: int = 10,
    player_pos: Tuple[int, int, int] = (0, 0, 0),
    minecraft_version: str = "1.18.2",
    orientation: str = "horizontal",
    build_seconds: Optional[float] = None,
    palette: Optional[str] = None,
) -> None:
    """
    - Added on release 0.0.1;
    - Coded originally on https://github.com/Eric-Mendes/pixel-art-map

    Saves an image as a minecraft datapack that when loaded into your world will build a pixel art of it on the player's position.

    Args
        image: Your image opened using the `PIL.Image` module or the image's path as `str`;
        path: The path that you want to save your datapack. Example: `/home/user/Documents/my_image_datapack`;
        lower_image_size_by: A factor that the function will divide your image's dimensions by. Defaults to `10`;
        player_pos: The player's (x, y, z) position. Defaults to `(0, 0, 0)`.
        minecraft_version: The minecraft version. Needs to be higher than or equal to `1.13.0`, and defaults to `1.18.2`.
        orientation: `"horizontal"` builds the art on the ground, to be seen from above or on a map. `"vertical"` builds it as a wall whose bottom left corner is `player_pos`, to be seen by a player who's south of it, looking north. Defaults to `"horizontal"`.
        build_seconds: When set, the art is built little by little during about this many seconds, from the bottom row to the top one, instead of all at once. It doesn't start by itself: run `/function pixelart-map:start` in the game. `/function pixelart-map:reset` stops it and replaces the art's whole area with air. Needs Minecraft `1.15` or higher. Defaults to `None`.
        palette: `"map"` picks the blocks by the color they have on a map. `"texture"` picks them by the average color of their texture, using only solid blocks that don't fall. Defaults to `"map"` when `orientation` is `"horizontal"`, and to `"texture"` when it is `"vertical"`.

    Returns
        `None`, but outputs a datapack on the given `path`.

    Raises
        ValueError: "Unsupported minecraft_version. If you feel like this is a mistake, open an issue at https://github.com/Eric-Mendes/unexpected-isaves/issues to let us know."
        ValueError: if `orientation`, `palette` or `build_seconds` is invalid, or if a vertical art doesn't fit the world's height.
    """
    if orientation not in ("horizontal", "vertical"):
        raise ValueError('orientation must be "horizontal" or "vertical".')
    if palette is None:
        palette = "texture" if orientation == "vertical" else "map"
    if palette not in ("map", "texture"):
        raise ValueError('palette must be "map" or "texture".')

    version = _parse_version(minecraft_version)
    _get_datapack_format(minecraft_version)  # Fails early if it isn't supported
    if build_seconds is not None:
        if build_seconds <= 0:
            raise ValueError("build_seconds must be greater than 0.")
        if version < _parse_version("1.15"):
            raise ValueError("build_seconds needs minecraft_version 1.15 or higher.")

    if isinstance(image, str):
        image = Image.open(image)

    image = image.convert("RGB")
    image = image.resize(
        (image.size[0] // lower_image_size_by, image.size[1] // lower_image_size_by)
    )
    rows = _nearest_blocks(image, palette)
    height = len(rows)
    x, y, z = player_pos

    if orientation == "vertical":
        lowest, highest = (-64, 319) if version >= (1, 18, 0) else (0, 255)
        if y < lowest or y + height - 1 > highest:
            raise ValueError(
                f"The art would go from y={y} to y={y + height - 1}, but the world goes from y={lowest} to y={highest}. Change player_pos or raise lower_image_size_by."
            )

    def fill(row, first, last, block):
        if orientation == "vertical":
            row_y, row_z = y + height - 1 - row, z
        else:
            row_y, row_z = y, z + row
        return f"fill {x + first} {row_y} {row_z} {x + last} {row_y} {row_z} {block}"

    if build_seconds is not None:
        __to_minecraft_save(
            [], path, minecraft_version, _animation(rows, fill, build_seconds)
        )
        return

    # Making the commands that when ran will build the image's pixel art.
    # Grouping by row or by column, whichever needs fewer commands.
    by_row = [fill(*run) for run in _runs(rows)]
    by_column = []
    for column, first, last, block in _runs([list(col) for col in zip(*rows)]):
        start = fill(first, column, column, block).split()[1:4]
        end = fill(last, column, column, block).split()[1:4]
        by_column.append(f"fill {' '.join(start)} {' '.join(end)} {block}")

    __to_minecraft_save(min([by_column, by_row], key=len), path, minecraft_version)


def to_ascii(
    image: Union[Image.Image, str],
    path: Optional[str] = None,
    cols: int = 80,
    scale: float = 0.43,
    more_levels: bool = False,
) -> str:
    """
    - Credits - https://www.geeksforgeeks.org/converting-image-ascii-image-python/

    Creates an ascii art out of an image.

    Args:
        image: Your image opened using the `PIL.Image` module or the image's path as `str`.
        path: The path that you want to save your `.txt` file, if you want to save it. Otherwise the function will only return the ascii art string.
        cols: Used for computing tile width. Defaults to `80`.
        scale: Used for computing tile height. Defaults to `0.43` - ok for a monospaced font like Courier.
        more_levels: When set to `True` uses more ascii characters (70). Defaults to `False` (10 ascii characters).

    Returns:
        The ascii art of the `image`.

    Raises:
        ValueError: "Image too small for specified cols."
    """
    # 70 levels of gray
    gscale1 = "$@B%8&WM#*oahkbdpqwmZO0QLCJUYXzcvunxrjft/\|()1{}[]?-_+~<>i!lI;:,\"^`'. "

    # 10 levels of gray
    gscale2 = "@%#*+=-:. "

    def getAverageL(image):
        """
        Given PIL Image, return average value of grayscale value
        """
        # get image as numpy array
        im = np.array(image)

        # get shape
        w, h = im.shape

        # get average
        return np.average(im.reshape(w * h))

    # open image and convert to grayscale
    if isinstance(image, str):
        image = Image.open(image)
    image = image.convert("L")

    # store dimensions
    W, H = image.size[0], image.size[1]

    # compute width of tile
    w = W / cols

    # compute tile height based on aspect ratio and scale
    h = w / scale

    # compute number of rows
    rows = int(H / h)

    # check if image size is too small
    if cols > W or rows > H:
        raise ValueError("Image too small for specified cols.")

    # ascii image is a list of character strings
    aimg = []
    # generate list of dimensions
    for j in range(rows):
        y1 = int(j * h)
        y2 = int((j + 1) * h)

        # correct last tile
        if j == rows - 1:
            y2 = H

        # append an empty string
        aimg.append("")

        for i in range(cols):
            # crop image to tile
            x1 = int(i * w)
            x2 = int((i + 1) * w)

            # correct last tile
            if i == cols - 1:
                x2 = W

            # crop image to extract tile
            img = image.crop((x1, y1, x2, y2))

            # get average luminance
            avg = int(getAverageL(img))

            # look up ascii char
            if more_levels:
                gsval = gscale1[int((avg * 69) / 255)]
            else:
                gsval = gscale2[int((avg * 9) / 255)]

            # append ascii char to string
            aimg[j] += gsval

    if path is not None:
        f = open(path, "w")

        # write to file
        for row in aimg:
            f.write(row + "\n")

        # cleanup
        f.close()

    # return txt image
    return "\n".join(aimg)


def to_rubiks(
    image: Union[Image.Image, str, os.PathLike],
    path: Union[str, os.PathLike],
    lower_image_size_by: int = 10,
    **spreadsheet_kwargs,
) -> int:
    """
    Saves an image as a `.xlsx` file by mapping its colors to the closest of the standard colors of a rubik's cube, then coloring its cells accordingly.

    Args
        image: Your image opened using the `PIL.Image` module or the image's path.
        path: The path that you want to save your output file. Example: `/home/user/Documents/my_image.xlsx`.
        lower_image_size_by: A factor that the function will divide your image's dimensions by. Defaults to `10`. It is very important that you lower your image's dimensions because a big image might take the function a long time to process plus your spreadsheet will probably take a long time to load on any software that you use to open it.
        image_position: a tuple determining the position of the top leftmost pixel. Cannot have negative values. Defaults to `(0,0)`.
        **spreadsheet_kwargs: Optional parameters to tweak the spreadsheet's appearance. The default values on `row_height` and `column_width` were specifically thought out so that they make the cells squared, however - as any hardcoded value - they might not do the trick on your device. That is when you might want to tweak them a little bit.
            row_height (`float`): the rows' height. Defaults to `15`.
            column_width (`float`): the columns' width. Defaults to `2.3`.
            delete_cell_value (`bool`): wheter to keep or not the text corresponding to that color. Defaults to `True`.
            zoom_scale (`int`): how much to zoom in or out on the spreadsheet. Defaults to `20` which seems to be the default max zoom out on most spreadsheet softwares.

    Returns
        An integer representing how many rubik's cubes are needed to make the generated image.
    """
    return rubiks.to_rubiks(image, path, lower_image_size_by, **spreadsheet_kwargs)
