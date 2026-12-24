/* Screen geometry of the radar scope. Shared by the UI code and tools/make_assets.py (which bakes
 * the scope background): change a number here, then rebuild the background.
 *
 * The panel's pixels are not square: 95.54 x 54.36 mm for 800 x 480 px, so a pixel is 0.1194 mm
 * wide and 0.1133 mm tall (1.0545 : 1). To keep rings round and bearings true on the real glass,
 * horizontal distances use SCOPE_R_X and vertical ones SCOPE_R_Y: rings are ellipses in pixels.
 *
 * The sensor sits at the apex (bottom centre, fully on screen); straight ahead is up the screen.
 * The fan is as large as fits with its tip visible: top at y 10, +-60 deg tips near the sides. */
#pragma once

#define SCOPE_APEX_X        400     /* sensor position on screen, px (tip of the fan, 6 px above the bottom) */
#define SCOPE_APEX_Y        474
#define SCOPE_RANGE_M       6       /* outer ring = 6 m */
#define SCOPE_RING_STEP_M   1       /* a ring every metre */
#define SCOPE_FOV_HALF_DEG  60      /* fan edges at +-60 deg (LD2450 field of view) */
#define SCOPE_R_Y           464     /* outer ring radius, vertical px  (77.3 px per metre); top at y 10 */
#define SCOPE_R_X           440     /* outer ring radius, horizontal px (464 / 1.0545); tips at x 19 / 781 */

/* metres in front of / beside the sensor -> screen px (float maths; callers round) */
#define SCOPE_PX_X(x_m)  (SCOPE_APEX_X + (x_m) * ((float)SCOPE_R_X / SCOPE_RANGE_M))
#define SCOPE_PX_Y(y_m)  (SCOPE_APEX_Y - (y_m) * ((float)SCOPE_R_Y / SCOPE_RANGE_M))
