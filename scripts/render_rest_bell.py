"""Render the two hammer strikes used by the iPhone and web rest timer."""
import math
from pathlib import Path
import random
import struct
import wave


SAMPLE_RATE = 44_100
SECOND_STRIKE = 0.195
DURATION = 0.88
OUTPUT = Path(__file__).resolve().parents[1] / "web" / "rest-complete.wav"

# A stamped steel bell has inharmonic modes. The close pair at the rim
# gives the sustained ring a slight beat as the short, bright modes die away.
# Each tuple is (frequency in Hz, relative amplitude, decay in seconds).
MODES = (
    (824, 0.64, 0.128), (833, 0.25, 0.153), (1431, 0.49, 0.123),
    (2179, 0.40, 0.082), (2932, 0.24, 0.062), (3953, 0.15, 0.041),
    (5270, 0.09, 0.023),
)


def render():
    samples = [0.0] * round(SAMPLE_RATE * DURATION)
    for start, strength, seed in [(0.0, 0.92, 7), (SECOND_STRIKE, 1.0, 19)]:
        rng = random.Random(seed)
        offset = round(start * SAMPLE_RATE)
        phases = [rng.uniform(-0.45, 0.45) for _ in MODES]
        last_noise = 0.0
        for i in range(offset, len(samples)):
            t = (i - offset) / SAMPLE_RATE
            ring = sum(gain * math.exp(-t / decay) * math.sin(math.tau * hz * t + phase)
                       for (hz, gain, decay), phase in zip(MODES, phases))
            noise = rng.uniform(-1, 1)
            impact = (noise - last_noise) * 0.20 * math.exp(-t / 0.003)
            last_noise = noise
            attack = 1 - math.exp(-t / 0.00065)
            samples[i] += strength * attack * (ring + impact)

    # Round off the hammer peaks for presence at normal media volume.
    samples = [math.tanh(1.65 * sample) for sample in samples]
    scale = 0.90 * 32767 / max(map(abs, samples))
    fade = round(0.025 * SAMPLE_RATE)
    pcm = [round(x * scale * min(1, (len(samples) - 1 - i) / fade))
           for i, x in enumerate(samples)]
    with wave.open(str(OUTPUT), "wb") as out:
        out.setparams((1, 2, SAMPLE_RATE, 0, "NONE", "not compressed"))
        out.writeframes(struct.pack(f"<{len(pcm)}h", *pcm))


if __name__ == "__main__":
    render()
