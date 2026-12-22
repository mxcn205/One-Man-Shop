"""Card stand with a price ticket holder. Drawn as a side view (y = front to back, z = up), then given a width."""
import math
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[3] / '.claude/skills/design-product/scripts'))
from solid import bar, save  # noqa: E402

WIDTH = 46          # holds a quarter of a business card, 44.5 x 25.4 mm
DEPTH = 66          # front to back
WALL = 1.8
TILT = 12           # slab lean, degrees from upright
SLOT = 9.4          # front to back room for the slab; the thickest slab is about 8.5
TICKET, SLOPE = 26.2, 33   # ticket height, and slope of the ticket face
TICKET_GAP, LIP = 0.9, 2.2  # room for the ticket's thickness, and how far each lip covers it


def step(p, *moves):
    for (dy, dz), length in moves:
        p = (p[0] + dy * length, p[1] + dz * length)
    return p


up = (math.sin(math.radians(TILT)), math.cos(math.radians(TILT)))        # along the slab
fwd = (-up[1], up[0])                                                      # towards the viewer
along = (math.cos(math.radians(SLOPE)), math.sin(math.radians(SLOPE)))    # up the ticket face
out = (-along[1], along[0])                                                # out of the ticket face
strip = lambda a, b, t=WALL, **k: bar(a, b, t, WIDTH, **k)

low = (3.6, 3.0)                                          # bottom corner of the ticket
high = step(low, (along, TICKET))
skin = -WALL / 2                                          # centre of the wall behind the ticket
part = strip((WALL / 2, WALL / 2), (DEPTH - WALL / 2, WALL / 2))                       # base
part += strip(step(low, (out, skin), (along, -1.5)), step(high, (out, skin), (along, 0.1)))    # ticket face
rise = TICKET_GAP + WALL / 2
for corner, way in ((low, -1), (high, 1)):                                              # lips that hold the ticket
    foot = step(corner, (along, way * WALL / 2))
    part += strip(step(foot, (out, -0.2)), step(foot, (out, rise)))
    part += strip(step(foot, (out, rise)), step(corner, (out, rise), (along, -way * (LIP - WALL / 2))))

lip_top = step(high, (along, 3.2), (out, rise))                                         # clear of the ticket
part += strip(step(high, (along, WALL / 2), (out, rise)), lip_top)
floor_front = step(lip_top, (up, -7.5), (fwd, -WALL / 2))                                  # slab sits 7.5 mm below the lip
floor_back = step(floor_front, (fwd, -SLOT))
part += strip(lip_top, step(floor_front, (fwd, WALL / 2), (up, -WALL / 2)))             # front lip
part += strip(step(floor_front, (up, -WALL / 2), (fwd, 1)), step(floor_back, (up, -WALL / 2), (fwd, -1)))  # floor
back = step(floor_back, (fwd, -WALL / 2))
part += strip((back[0] - up[0] / up[1] * (back[1] - WALL / 2), WALL / 2), step(back, (up, 40)))             # back rest
part += strip(step(back, (up, 16)), (DEPTH - 8, WALL / 2))                              # rear brace

if __name__ == '__main__':
    print('slab sits at', [round(v, 2) for v in floor_back], 'ticket low', low, 'high', [round(v, 2) for v in high])
    save(part, HERE)
