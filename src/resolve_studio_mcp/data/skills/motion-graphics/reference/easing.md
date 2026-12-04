# Easing

An ease shapes the way FROM a key TO the next one (as in CSS). Write it on the first key: `[[0, 0, 'cubic_out'], [12, 1]]`.
The ease of the last key does nothing.

## The eases
| Name | Looks like | Use for |
|---|---|---|
| `linear` | constant speed | spins, scrolls, the middle points of a route |
| `hold` (`step`) | stays, then jumps | blinking, cuts inside an animation |
| `ease_out`, `cubic_out`, `quart_out` | fast start, soft stop (stronger in this order) | things that come IN |
| `expo_out` | very fast start, long soft stop | snappy modern titles |
| `ease_in`, `cubic_in` | soft start, fast end | things that go OUT |
| `in_out`, `sine_io`, `cubic_io`, `expo_io` | soft start and soft stop | moves inside the picture, camera moves |
| `ease` | the usual web ease | small UI-like moves |
| `out_back(0.08)` | goes 8 % too far, comes back | pops, playful titles |
| `in_back` | goes back a little before it starts | cartoon anticipation |
| `settle(0.08)` | too far, back a bit too far, rests | landing with weight |
| `elastic` | swings like a spring | rarely; it is loud |
| `bounce` | falls and bounces | drop-ins |
| `[x1, y1, x2, y2]` | your own curve | when a designer gives numbers |

## Timing (defaults to tune, not rules)
At 24 or 25 frames per second:
| Move | Frames |
|---|---|
| Title pops or drops in | 10 to 14 (12) |
| Camera settles | 6 |
| Whip pan, each side of the cut | 4 |
| Text slides in | 12 to 16 |
| Hook text of a short video | about 20 |
| Fade in or out | 8 to 12 |
| Letters one after another | 1 to 3 frames between letters |
| Parts of a lower third | 3 to 5 frames apart |

At 50 or 60 frames per second, double the frames.

## Good habits
- Flatten the last key: a move that comes in must stop softly (`*_out`, `in_out`) unless it overshoots on purpose.
- Overshoot only where the tone fits: fun, sport, children, social media. Not for news, sad topics or luxury brands.
- 5 to 15 % overshoot looks lively; more than 25 % looks like a cartoon.
- Points of a route move at constant speed (`linear`); only the first and the last piece ease.
- Fast moves (more than about 8 % of the picture per frame) need motion blur: `MotionBlur = 1` on the Transform or Merge.
- Let words rest long enough to read them twice.

## The handles (how the server writes a curve)
For a piece of D frames and a change of dV, the curve `[x1, y1, x2, y2]` becomes:
- right handle of the first key: `{1: x1 * D, 2: y1 * dV}`
- left handle of the second key: `{1: (x2 - 1) * D, 2: (y2 - 1) * dV}`

Fusion takes these as offsets from their key when a script sets them (`SetKeyFrames`). In `.setting` and `.comp` files the handles are
absolute places (key frame + offset, key value + offset); `save_macro` and the dry run of `fusion_build` write them that way.
Elastic and bounce are written as extra keys. Every curve is read back and compared with the math, within 0.5 %.
