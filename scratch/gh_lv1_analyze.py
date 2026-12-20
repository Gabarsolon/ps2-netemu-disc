from pathlib import Path
import os
import pyghidra
from pyghidra.launcher import HeadlessPyGhidraLauncher
H=Path(r"C:\Users\remus\ps2-netemu-disc"); WORK=H/"scratch"/"gh_lv1_proj"
WORK.mkdir(parents=True,exist_ok=True)
BIN=H/"local_only"/"lv1_full_16m.bin"
L=HeadlessPyGhidraLauncher(); L.java_home=os.environ["JAVA_HOME"]
L.add_vmargs("-Xmx8G","-Duser.home="+str(WORK),"-Dapplication.settingsdir="+str(WORK/"settings"),"-Djava.io.tmpdir="+str(WORK/"tmp"))
L.start()
import time
t0=time.time()
with pyghidra.open_program(str(BIN),project_location=str(WORK),project_name="lv1a",analyze=True,language="PowerPC:BE:64:default") as flat:
    p=flat.getCurrentProgram()
    print("ANALYZED in %.0fs; functions:"%(time.time()-t0), p.getFunctionManager().getFunctionCount())
    # save
    from ghidra.framework.model import DomainFile
    df=p.getDomainFile()
    try:
        p.save("auto-analyzed", None)
        df.save(None)
    except Exception as e:
        print("save:",e)
print("DONE_SAVE")
