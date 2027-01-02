"""Original MIT comparison fixtures. Values illustrate software behavior only."""
from pathlib import Path
import sys


def generate(folder):
    folder.mkdir()
    for name, acceleration, force, delay, stop in (
        ("baseline", 30, 100, 0, 60), ("balanced", 25, 94, 0, 60),
        ("softer", 23, 112, 3, 60), ("stiffer", 36, 108, 0, 60),
        ("repeat", 30.2, 99, 1, 60), ("partial", 22, 80, 0, 18)
    ):
        run = folder/name
        run.mkdir()
        with (run/"nodout").open("x") as nodes, (run/"secforc").open("x") as sections:
            print("$ Synthetic acceleration in m/s2, time in ms",file=nodes)
            print("$ Synthetic force in kN, time in ms",file=sections)
            print("line#1 section# time x-force y-force z-force total-force",file=sections)
            for t in range(stop+1):
                pulse = max(0, 1-abs(t-delay-30)/20)
                f = pulse*force
                print(f"(at time {t})\nnodal point x-accl y-accl z-accl\n101 {-pulse*acceleration:.8g} 0 0",file=nodes)
                print(f"71 {t} {f:.8g} 0 0 {f:.8g}",file=sections)


if __name__ == "__main__":
    generate(Path(sys.argv[1]))
