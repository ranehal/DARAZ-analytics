# DarazPulse: launch film spec

**Goal.** Show that marketplace prices come and go like trains.

**Idea.** A split-flap departures board. The camera never moves; everything on screen is a flap, photos included.

## Output

1920 × 1080, 30 fps, 20.3 s (609 frames), H.264 with AAC sound, no voiceover. Built as HTML with a paused GSAP timeline and rendered frame by frame with HyperFrames.

## Time

Music at 129.95 BPM: one beat is 0.462 s, or 13.9 frames. Cuts and landings are placed against that beat.

## Look

- Board `#12110f`, flap `#242220`, chalk `#fff6e9`, orange `#ff6a00`
- Big Shoulders Display 900, one letter per flap; Chivo Mono for the address
- A 4 px slit crosses every flap

## Motion

- A letter turns through 3 to 7 real letters, 0.055 s each
- Photos turn in 10 slices, 0.035 s apart
- No camera, no blur, no fade
- Titles stand still once they have landed; the end card holds

## Shots

| Time | Frames | What happens |
|---|---|---|
| 0 to 3.6 s | 0 to 107 | 27,862 / DARAZ PRICES / NOW BOARDING |
| 3.6 to 7.4 s | 108 to 221 | Five departures: was and now, with photos |
| 7.4 to 12.9 s | 222 to 386 | One baby ball, 25 recorded prices on the beat, ending at ৳135, the lowest yet |
| 12.9 to 15.6 s | 387 to 467 | 772 at their low, 318 are high: wait for it |
| 15.6 to 17.5 s | 468 to 524 | The real dashboard turns in, 12 slices |
| 17.5 to 20.3 s | 525 to 608 | DARAZPULSE: every price has a timetable |

## Not allowed

No glow, no scan lines, no easing on letters. No dark void with a glow, no purple gradient, no invented numbers or reviews.

## Facts

- Every price, date and total comes from this repo's own recorded data. The dashboard on screen is the live page.
- A price counts as a low only if it has been at least 3% and ৳1 higher before.

## Sound

Music: Mixkit, free licence. Effects: Pixabay licence. The sounds sit on visible actions.
