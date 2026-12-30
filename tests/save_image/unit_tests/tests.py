import json
import os
import tempfile
import unittest
from pathlib import Path
from openpyxl import load_workbook, styles
from PIL import Image

from unexpected_isaves.save_image import to_excel, to_minecraft, to_ascii

IMG_PATH = f"{os.path.abspath(str(Path(__file__).parent.parent.parent))}/assets/python-logo.png"


class TestToExcel(unittest.TestCase):
    def test_default(self):
        outfile_path = tempfile.mkstemp()[1] + ".xlsx"
        try:
            to_excel(image=IMG_PATH, path=outfile_path)
            wb = load_workbook(outfile_path)
        finally:
            os.remove(outfile_path)
        ws = wb.active
        # decode expected value from json file
        __location__ = os.path.realpath(
            os.path.join(os.getcwd(), os.path.dirname(__file__))
        )
        expected_file = open(
            os.path.join(
                __location__,
                f"{os.path.abspath(str(Path(__file__).parent.parent))}/fixtures/to_excel_expected.json",
            ),
            "r",
        )
        expected_default = json.load(expected_file)
        expected_file.close()
        # verifies one cell, one row further than the image
        for r in range(0, 204 + 1):
            for c in range(0, 186 + 1):
                cell = ws.cell(row=r + 1, column=c + 1)
                h = cell.fill.start_color.index
                e = expected_default[r][c]
                m1 = f"Cell {r+1}:{c+1} should be {e}, received {h}"
                self.assertEqual(h, e, m1)
                m2 = f"Cell {r+1}:{c+1} should be empty"
                self.assertEqual(cell.value, None, m2)


def run_datapack(path, folder="function"):
    """Runs the datapack's commands. Returns the world and the ticks that it took."""
    functions = Path(path) / "data" / "pixelart-map" / folder
    world, tick, name = {}, 0, "load"
    if (functions / "start.mcfunction").exists():
        name = "step_0"
    while name:
        commands = (functions / f"{name}.mcfunction").read_text().splitlines()
        name = None
        for command in commands:
            args = command.split()
            if args[0] == "schedule":
                name = args[2].split(":")[1]
                tick += int(args[3][:-1])
                continue
            x1, y1, z1, x2, y2, z2 = map(int, args[1:7])
            for x in range(x1, x2 + 1):
                for y in range(y1, y2 + 1):
                    for z in range(z1, z2 + 1):
                        assert (x, y, z) not in world, "block placed twice"
                        world[x, y, z] = args[7]
    return world, tick


class TestToMinecraft(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = os.path.join(self.tmp.name, "art")
        # 3x2: red, green, blue / black, black, white
        self.image = Image.new("RGB", (3, 2))
        self.image.putdata(
            [(142, 33, 33), (73, 91, 36), (45, 47, 143), (8, 10, 15), (8, 10, 15)]
            + [(255, 255, 255)]
        )

    def make(self, image=None, **kwargs):
        kwargs = {
            "lower_image_size_by": 1,
            "minecraft_version": "1.21.11",
            **kwargs,
        }
        to_minecraft(image or self.image, self.path, **kwargs)

    def test_colors_dont_overflow(self):
        self.make(palette="map")
        world, _ = run_datapack(self.path)
        self.assertEqual(world[0, 0, 1], "minecraft:black_wool")
        self.assertEqual(world[2, 0, 1], "minecraft:snow")

    def test_vertical_is_not_upside_down(self):
        self.make(orientation="vertical", player_pos=(10, 64, 5))
        world, _ = run_datapack(self.path)
        self.assertEqual(
            world,
            {
                (10, 65, 5): "minecraft:red_concrete",
                (11, 65, 5): "minecraft:green_concrete",
                (12, 65, 5): "minecraft:blue_concrete",
                (10, 64, 5): "minecraft:black_concrete",
                (11, 64, 5): "minecraft:black_concrete",
                (12, 64, 5): "minecraft:white_wool",
            },
        )

    def test_animation_builds_the_same_art(self):
        image = Image.open(IMG_PATH)
        for orientation in ("horizontal", "vertical"):
            for seconds in (0.05, 1, 7.3, 100):
                args = {"lower_image_size_by": 50, "orientation": orientation}
                self.make(image, **args)
                expected, _ = run_datapack(self.path)
                self.make(image, build_seconds=seconds, **args)
                world, ticks = run_datapack(self.path)
                self.assertEqual(world, expected)
                self.assertAlmostEqual(ticks, seconds * 20, delta=2)
                # leaves nothing of the animation behind for the next build
                self.make(image, **args)

    def test_animation_starts_from_the_bottom(self):
        self.make(orientation="vertical", build_seconds=0.3)
        functions = Path(self.path) / "data/pixelart-map/function"
        self.assertEqual(
            (functions / "step_0.mcfunction").read_text().splitlines(),
            [
                "fill 0 0 0 0 0 0 minecraft:black_concrete",
                "schedule function pixelart-map:step_1 1t",
            ],
        )
        self.assertEqual((functions / "load.mcfunction").read_text(), "")

    def test_versions(self):
        for version, folder, expected in [
            ("1.13", "functions", {"pack_format": 4}),
            ("1.20.2", "functions", {"pack_format": 18}),
            ("1.20.6", "functions", {"pack_format": 41}),
            ("1.21", "function", {"pack_format": 48}),
            ("1.21.10", "function", {"min_format": [88, 0], "max_format": [88, 0]}),
            ("26.1", "function", {"min_format": [101, 1], "max_format": [101, 1]}),
        ]:
            self.path = os.path.join(self.tmp.name, version)
            self.make(minecraft_version=version)
            pack = json.loads((Path(self.path) / "pack.mcmeta").read_text())["pack"]
            pack.pop("description")
            self.assertEqual(pack, expected)
            for file in (
                f"data/pixelart-map/{folder}/load.mcfunction",
                f"data/minecraft/tags/{folder}/load.json",
            ):
                self.assertTrue((Path(self.path) / file).exists(), file)

    def test_invalid_arguments(self):
        for kwargs in [
            {"minecraft_version": "1.12.2"},
            {"minecraft_version": "99.1"},
            {"minecraft_version": "abc"},
            {"orientation": "diagonal"},
            {"palette": "other"},
            {"build_seconds": 0},
            {"build_seconds": 1, "minecraft_version": "1.14.4"},
            {"orientation": "vertical", "player_pos": (0, 319, 0)},
        ]:
            with self.subTest(kwargs), self.assertRaises(ValueError):
                self.make(**kwargs)


ascii_expected_default = """@@@@@@@@@@@@@@@@@@@@@@@@@%%##*****+++++++******###%@@@@@@@@@@@@@@@@@@@@@@@@@@@@@
@@@@@@@@@@@@@@@@@@@@@@#*+++++++++++++++++************#@@@@@@@@@@@@@@@@@@@@@@@@@@
@@@@@@@@@@@@@@@@@@@@%+++++####*++++++++****************#@@@@@@@@@@@@@@@@@@@@@@@@
@@@@@@@@@@@@@@@@@@@@*+++*@@@@@@#+++++********************@@@@@@@@@@@@@@@@@@@@@@@
@@@@@@@@@@@@@@@@@@@@++++*@@@@@@#+++**********************@@@@@@@@@@@@@@@@@@@@@@@
@@@@@@@@@@@@@@@@@@@@+++++*####*++************************@@@@@@@@@@@@@@@@@@@@@@@
@@@@@@@@@@@@@@@@@@@@+++++++++++**************************@@@@@@@@@@@@@@@@@@@@@@@
@@@@@@@@@@@@@@@@@@@@###################******************@@@@@@@@@@@@@@@@@@@@@@@
@@@@@@@@@@%%%%%%%%%%%%%%%%%%%%%%%%%%%%#******************@@%********#%@@@@@@@@@@
@@@@@%#*+++++++++++++++++********************************@@*:::::::::::-*@@@@@@@
@@@%+++++++++++++++++++**********************************@@*:::::::::::::-%@@@@@
@@*++++++++++++++++++************************************@@*:::::::::::::::%@@@@
@#+++++++++++++++++**************************************@@*:::::::::::::::-@@@@
@++++++++++++++++***************************************#@@-::::::::::::::::*@@@
#++++++++++++++****************************************%@@-:::::::::::::::::-@@@
*++++++++++++***************************************#%@@*::::::::::::::::::::%@@
+++++++++++*************#%%%@@@@@@@@@@@@@@@@@@@@@@@@%*=::::::::::::::::::::::#@@
+++++++++************#@@%*+=----------------------:::::::::::::::::::::::::::#@@
*++++++************#@@*-:::::::::::::::::::::::::::::::::::::::::::::::::::::%@@
%++++*************%@%-::::::::::::::::::::::::::::::::::::::::::::::::::::::=@@@
@*+***************@@-:::::::::::::::::::::::::::::::::::::::::::::::::::::::%@@@
@@***************#@@:::::::::::::::::::::::::::::::::::::::::::::::::::::::#@@@@
@@%**************#@@::::::::::::::::::::::::::::::::::::::::::::::::::::::*@@@@@
@@@@#************#@@::::::::::::::::::::::::::::::::::::::::::::::::::::=%@@@@@@
@@@@@@%##********#@@:::::::::::::::::::-----------------------------=+*%@@@@@@@@
@@@@@@@@@@@@@@@@@@@@::::::::::::::::::=@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@
@@@@@@@@@@@@@@@@@@@@:::::::::::::::::::::::::::::::::::::#@@@@@@@@@@@@@@@@@@@@@@
@@@@@@@@@@@@@@@@@@@@:::::::::::::::::::::::::::::-:::::::#@@@@@@@@@@@@@@@@@@@@@@
@@@@@@@@@@@@@@@@@@@@::::::::::::::::::::::::::*@@@@#-::::#@@@@@@@@@@@@@@@@@@@@@@
@@@@@@@@@@@@@@@@@@@@-::::::::::::::::::::::::=@@@@@@*::::%@@@@@@@@@@@@@@@@@@@@@@
@@@@@@@@@@@@@@@@@@@@%-::::::::::::::::::::::::+%@@%*-:::*@@@@@@@@@@@@@@@@@@@@@@@
@@@@@@@@@@@@@@@@@@@@@@*-:::::::::::::::::::::::::::::-+%@@@@@@@@@@@@@@@@@@@@@@@@
@@@@@@@@@@@@@@@@@@@@@@@@@#+=-::::::::::::::::::::=+*%@@@@@@@@@@@@@@@@@@@@@@@@@@@
@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@%##**+++++++**##%@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@
@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@
@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@@
@@@@@@@@@@@@@@@@@@@@%%###*****+++++++++++++++++*****###%%%@@@@@@@@@@@@@@@@@@@@@@"""

ascii_expected_30_cols = """@@@@@@@@#***+++****#%@@@@@@@@@
@@@@@@@#+%@%++*******%@@@@@@@@
@@@@@@@%*************%@@@@@@@@
@@#**********#*******%+---+%@@
%+++++++*************%=:::::#@
*+++++**************#*::::::-@
++++****#*+++++++++=:::::::::@
#+****##::::::::::::::::::::+@
@#****#+:::::::::::::::::::=@@
@@@%%%@+::::::-++++++*####%@@@
@@@@@@@*:::::::::=*=:*@@@@@@@@
@@@@@@@%-::::::::+#==%@@@@@@@@
@@@@@@@@@@#**+++**#@@@@@@@@@@@
@@@@@@@@%%#########%%@@@@@@@@@"""


class TestToASCII(unittest.TestCase):
    def test_default(self):
        self.assertEqual(to_ascii(image=IMG_PATH), ascii_expected_default)

    def test_custom_cols(self):
        self.assertEqual(to_ascii(image=IMG_PATH, cols=30), ascii_expected_30_cols)


if __name__ == "__main__":
    unittest.main()
