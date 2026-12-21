// One-piece counter display prototype v0.1. Dimensions in mm.
// Print on its side as exported. The back of the display is at +X.
// First fit-test with an inexpensive dummy. Avoid contact with raw cards.
width = 46;         // extrusion width in use
depth = 60;     
base = 2.8;
gap = 7.6;          // horizontal gap for the card case
tilt = 11;          // degrees from vertical
label = 1.45;       // paper ticket slot, measured horizontally
back = 16+gap;
run = tan(tilt);
assert(width>20 && gap>=5 && gap<=12 && tilt>0 && tilt<=16 && label>=1 && label<=3);
profile = [
 [0,0],[depth,0],[depth,base-0.7],[depth-0.7,base],
 [back+9,base],[back+4+5*run,base+5],
 [back+3+26*run,base+26],[back+2.4+27*run,base+27],
 [back+0.6+27*run,base+27],[back+26*run,base+26],[back,base],
 [16,base],[16+8*run,base+8],[15.3+8*run,base+8.7],
 [13.5+8*run,base+8.7],[12.5,base],[7.8+label,base],
 [7.2+label,base+6],[6.7+label,base+6.5],[5.2+label,base+6.5],
 [4.8+label,base+6],[4+label,base],[4,base],
 [4.8,base+6],[4.4,base+6.5],[2.9,base+6.5],[2.4,base+6],
 [1.6,base],[0.7,base],[0,base-0.7]
];
linear_extrude(height=width,convexity=6) polygon(points=profile);
