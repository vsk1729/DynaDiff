"""Generate an original MIT synthetic rail assembly for 3D location checks."""
from pathlib import Path
from shutil import copyfile
import sys


def generate(folder):
    source = Path(__file__).resolve().parent/"investigation"
    folder.mkdir()
    for side in ("base", "revised"):
        run = folder/side
        run.mkdir()
        for name in ("messag", "d3hsp", "matsum"):
            copyfile(source/side/name, run/name)
        # Reuse the project's invented properties, diagnostics and changed node 7.
        header = (source/side/"model.k").read_text().split("*NODE")[0]
        corners = [(0,0,0),(1,0,0),(1,1,0),(0,1,0),(0,0,1),(1,0,1),(1,1,1),(0,1,1)]
        ids = {pos:i for i,pos in enumerate(corners,1)}
        solids, shells = [], []
        for j in (-1,0,1):
            for i in range(-6,7):
                nodes = [ids.setdefault((i+x,j+y,z),len(ids)+1) for x,y,z in corners]
                eid = 101 if i==j==0 else 1000+len(solids)
                solids.append([eid,10,*nodes])
                shells.append([201 if eid==101 else eid+1000,20,*nodes[:4]])
        with (run/"model.k").open("x",encoding="ascii") as out:
            out.write(header)
            print("*NODE",file=out)
            for (x,y,z),nid in ids.items():
                height = -.5 if side=="revised" and nid==7 else z*2
                print(nid,x*2,y*2,height,sep=",",file=out)
            for label,rows in (("*ELEMENT_SOLID",solids),("*ELEMENT_SHELL",shells)):
                print(label,file=out)
                for row in rows:
                    print(*row,sep=",",file=out)
            print("*END",file=out)


if __name__ == "__main__":
    generate(Path(sys.argv[1]))
