# The Rule of Six (Walter Murch, In the Blink of an Eye, 2001)

Own words; the weights are the book's. An ideal cut satisfies all six; when one must give way, give up from the bottom.

| Criterion | Weight | The question to ask at the cut |
|---|---|---|
| Emotion | 51 % | Does it carry what the viewer should feel at this moment? |
| Story | 23 % | Does it move the story forward? |
| Rhythm | 10 % | Is it at a rhythmically interesting, right moment? |
| Eye-trace | 7 % | Does the next shot start where the eye already is? |
| 2D plane | 5 % | Is screen direction and position kept? |
| 3D space | 4 % | Is the physical space of the scene kept? |

How the server uses it: a plan beat whose cut gives up a criterion carries `murch: {gave_up: <criterion>, why: ...}`;
`resolve-studio:plan_edit` writes it for jump cuts (3D space given up on purpose), and the beat check refuses a trade-off
without a reason.
