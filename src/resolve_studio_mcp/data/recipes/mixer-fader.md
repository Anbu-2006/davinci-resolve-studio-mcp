# Mixer fader
1. `open_page page='fairlight'`, then `ui_look max_edge=2400`. No mixer on the right? Click "Mixer" at the top.
2. Drag the fader handle of the track up or down. The number above it (and in the track header) shows dB.
3. Exact: look, correct with short drags until the number fits. 0.0 is unchanged loudness.
4. Proof: the number in `ui_look`. For a finished mix: render, then `analyze action='loudness'`.
