"""Six-pocket card sorting tray. x = left to right, y = front to back, z = up. All sizes in mm."""
import math
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[3] / '.claude/skills/design-product/scripts'))
from solid import bar, box, extrude, save, side  # noqa: E402

COLS, ROWS = 2, 3
POCKET = 78         # a 3 x 4 inch top loader is about 76.2 wide
PITCH = 44          # front to back, one row to the next
LEAN = 40           # degrees from upright; prints without supports
WALL, RIB, FLOOR = 1.4, 1.4, 1.2
SLOPE = 44          # length of each sloped wall
RIB_HIGH = 16       # height of the walls between columns
SCOOP, SCOOP_LOW = 46, 9    # finger scoop width, and how high above the table it starts
FOOT = 176          # base reaches this far back so a full back row cannot tip the tray

s, c = math.sin(math.radians(LEAN)), math.cos(math.radians(LEAN))
wide = COLS * POCKET + (COLS + 1) * RIB
feet = [1.2 + i * PITCH for i in range(ROWS + 1)]
last = feet[-1]

part = box(wide, last + 4, FLOOR)
for col in range(COLS):
    x = RIB + col * (POCKET + RIB) + (POCKET - SCOOP) / 2
    for y in feet[:-1]:                                       # open floor, leaving a ledge for card edges
        part -= box(SCOOP, PITCH - 14, 9).move(x, y + 8, -4)
part += box(wide, 8, FLOOR).move(0, FOOT - 8, 0)              # back foot
for y in feet:
    part += bar((y, WALL / 2), (y + SLOPE * s, WALL / 2 + SLOPE * c), WALL, wide - 0.8).move(0.4)
for col in range(COLS):                                       # scoops through every sloped wall
    x = RIB + col * (POCKET + RIB) + (POCKET - SCOOP) / 2
    outline = [(0, 60), (0, SCOOP_LOW + 9), (3, SCOOP_LOW + 3), (9, SCOOP_LOW),
               (SCOOP - 9, SCOOP_LOW), (SCOOP - 3, SCOOP_LOW + 3), (SCOOP, SCOOP_LOW + 9), (SCOOP, 60)]
    part -= extrude(outline, 260).turn('x', 90).move(x, 230, 0)
rib = [(0, 0), (FOOT, 0), (FOOT, 3), (last + RIB_HIGH * s / c, RIB_HIGH), (RIB_HIGH * s / c, RIB_HIGH)]
for col in range(COLS + 1):
    part += side(rib, RIB).move(col * (POCKET + RIB))

if __name__ == '__main__':
    print('wide', wide, 'feet', feet)
    save(part, HERE)
