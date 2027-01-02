"""Write two original, MIT-licensed synthetic NODOUT histories into a new directory."""
from math import pi, sin
from pathlib import Path
import sys


def generate(folder):
    folder.mkdir()
    for name, onset, amplitude in (("base", 15, 30), ("revised", 19, 36)):
        run = folder/name
        run.mkdir()
        with (run/"nodout").open("x", encoding="ascii") as out:
            print("$ Synthetic acceleration in m/s^2, time in ms", file=out)
            for i in range(801):
                t = i/10
                phase = (t-onset)/40
                x = 0.
                if 0 < phase < 1:
                    x = -amplitude*sin(pi*phase)**2*(1+.18*sin(80*pi*phase))
                print(f"nodal print out for time step {i} ( at time {t} )", file=out)
                print("nodal point x-accl y-accl z-accl", file=out)
                print(f"101 {x:.10g} 0 0", file=out)


if __name__ == "__main__":
    generate(Path(sys.argv[1]))
